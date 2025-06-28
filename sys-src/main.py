from flask import Flask, render_template, request
from flask_socketio import SocketIO,emit, join_room
import random 

#Flask Grundkonfiguration
app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app)
rooms = {}

@app.route('/')
def index():
    return render_template('maindesign.html')

@socketio.on('join')
def handle_join(data): 
    room = data ['room']
    mode = data.get('mode','1')
    join_room(room)
    if room not in rooms:
            if mode == '4': 
                 board = [''] * 36
            else:
                 board = [''] *9
            #Superfeld
            if mode == '2':
                
                superfeld = random.choice(range(9))
                rooms[room] = {
                    'board': board, 
                    'turn' : 'X',
                    'players':[],
                    'mode': mode,
                    'superfeld': superfeld
                }
            #4-Steine Modus
            elif mode == '3':
                 
                 rooms[room] = {
                    'board': board, 
                    'turn' : 'X',
                    'players':[],
                    'mode': mode,
                    'positions': {'X':[],'O':[]}
                 }
            # Shoot-Modus
            elif mode == '4':
                 revolver = {
                      'chambers':6,
                      'bullets':2,
                      'positions': list(range(6)),
                      'loaded_positions': random.sample(range(6),2)

                 }
                 rooms[room] = {
                      'board': board,
                      'turn': 'X',
                      'players':[],
                      'mode':mode,
                      'points':{'X':0,'O': 0},
                      'revolver': revolver,
                      'game_over':False
                 }
            else:
                rooms[room] = {
                        'board': board,
                        'turn' : 'X',
                        'players':[],
                        'mode': mode
                }
            
        
    #Spieler zur Raumliste hinzufügen
    if request.sid not in rooms[room]['players'] and len (rooms[room]['players']) < 2:
        rooms[room]['players'].append(request.sid)

    player_num = rooms[room]['players'].index(request.sid)
    symbol = 'X' if player_num == 0 else 'O'
    emit ('status',{'msg':f"Spieler {symbol} ist beigetreten (Modus {rooms[room]['mode']})", 'player':symbol},room = request.sid)
    # Bei 2 Spielern das Spiel starten
    if len(rooms[room]['players']) == 2:
        emit('start', {
            'board': rooms[room]['board'],
            'turn': rooms[room]['turn'],
            'mode':rooms[room]['mode']
        }, room = room)
# Zug Event
@socketio.on('move')
def handle_move(data):
    room = data['room']
    dex = data['index']
    player = data['player']
    game = rooms.get(room)

    if not game or player != game ['turn'] or game ['board'][dex] != '':
        return
    mode = game.get('mode','1')
    #Superfeld
    if mode == '2':
         game['board'][dex] = player
         if dex == game['superfeld']:
              opponent = 'O' if player == 'X' else 'X'
              opponent_indices = [i for i,v in enumerate(game['board']) if v == opponent]

              emit('superfeld_trigger',{
                   'indices': opponent_indices
              }, room=room)
              def delayed_clear():
                   socketio.sleep(2)
                   for i in opponent_indices:
                        game['board'][i] = ''
                   empty = [i for i,v in enumerate(game['board']) if v == '']
                   if empty:
                        game['superfeld'] = random.choice(empty)
                   socketio.emit('update', {
                         'board': game['board'],
                         'turn': game['turn']
                   },room = room)
              socketio.start_background_task(delayed_clear)
    #4 Steine
    elif mode == '3':
         positions = game['positions'][player]
         if len(positions) < 4:
              positions.append(dex)
              game['board'][dex] = player
         else:
              removed = positions.pop(0)
              game['board'][removed] = ''
              positions.append(dex)
              game['board'][dex] = player
              emit('rotation_removed',{'index': removed}, room = room)
    #Shoot Modus
    elif mode == '4':
         game['board'][dex] = player
         new_pts = count_points(game['board'],player)
         if new_pts > game['points'][player]:
              game['points'][player] = new_pts
              hit =revolver_spin(game['revolver'])
              emit ('revolver_effect',{'hit': hit},room = room)
              if hit:
                   game['game_over'] = True
                   socketio.sleep(2)
                   emit('game_over', {
                        'winner':player,
                        'reason': 'Revolver ausgelöst'
                   },room = room)
                   rooms.pop(room,None)
                   return
              
    else:
         
        game['board'][dex] = player

    game['turn'] = 'O' if player == 'X' else 'X'

    emit('update', {
        'board': game['board'],
        'turn': game['turn'],
        'points':game.get('points',{'X':0,'O':0}),
        'revolver': game.get('revolver')

    }, room= room)


    if mode != '4':
        result = check_winner(game['board'])
        if isinstance(result,dict):
            emit('highlight_winner', {'combo': result['combo']}, room=room)
            socketio.sleep(2)
            emit('winner',{'winner': result['winner']},room = room)
            rooms.pop(room,None)

def count_points(board,player):
     size = 6
     points = 0
    # Punkte zählen für die 4er Reihen
     def line(cells):
          return all(board[c] == player for c in cells)
     
     for r in range(size):
          for c in range(size -3):
               if line([r* size + c + i for i in range(4)]):
                    points +=1
     for c in range(size):
          for r in range(size -3):
               if line([(r +i) * size + c for i in range(4)]):
                    points +=1
     for r in range(size - 3):
          for c in range(size -3):
               if line([(r+ i) * size + c + i for i in range(4)]):
                    points +=1
     for r in range(3, size):
          for c in range(size -3):
               if line([(r-i)* size + c + i for i in range(4)]):
                    points +=1
     return points
#Hilfsfunktion Revolverauslösung
def revolver_spin(revolver):
     if revolver['chambers'] <= 0:
          return False
     chamber = revolver['positions'].pop(0)
     revolver['chambers'] -=1
     hit = chamber in revolver['loaded_positions']
     if hit:
          revolver['loaded_positions'].remove(chamber)
          revolver['bullets'] -= 1
     return hit

# Hilfsfunktion bei klassischem Tic Tac Toe
def check_winner(board):
    wins = [
        [0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]
    ]
    for combo in wins:
        if board[combo[0]] and all(board[i] == board[combo[0]] for i in combo):
                    return {'winner': board[combo[0]],'combo':combo}
    if '' not in board:
        return {'winner': 'Unentschieden','combo': []}
    return None
#Startpunkt für den Servver
if __name__ == '__main__':
    socketio.run(app, debug=True)
