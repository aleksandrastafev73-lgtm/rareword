from flask import Flask, render_template, request, jsonify, session
from game import Game
import secrets

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
game = Game()

@app.get("/")
def index():
    return render_template("index.html")

@app.post("/api/create")
def create():
    data = request.get_json(silent=True) or {}
    nickname = str(data.get("nick", "")).strip()[:20]
    if not nickname:
        return jsonify(error="Введите ник."), 400
    room_id, player_id = game.create(nickname)
    session["room_id"], session["player_id"] = room_id, player_id
    return jsonify(url=f"/room/{room_id}")

@app.post("/api/join/<room_id>")
def join(room_id):
    data = request.get_json(silent=True) or {}
    nickname = str(data.get("nick", "")).strip()[:20]
    try:
        player_id = game.join(room_id.upper(), nickname)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    session["room_id"], session["player_id"] = room_id.upper(), player_id
    return jsonify(url=f"/room/{room_id.upper()}")

@app.get("/room/<room_id>")
def room_page(room_id):
    if session.get("room_id") != room_id or not session.get("player_id"):
        return render_template("index.html", code=room_id)
    return render_template("game.html", rid=room_id)

@app.get("/api/state/<room_id>")
def state(room_id):
    try:
        return jsonify(game.state(room_id, session.get("player_id")))
    except ValueError as exc:
        return jsonify(error=str(exc)), 404

@app.post("/api/start/<room_id>")
def start(room_id):
    try:
        game.start(room_id, session.get("player_id"))
        return jsonify(ok=True)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.post("/api/answer/<room_id>")
def answer(room_id):
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(game.answer(room_id, session.get("player_id"), str(data.get("answer", ""))))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.post("/api/next/<room_id>")
def next_turn(room_id):
    try:
        game.next(room_id, session.get("player_id"))
        return jsonify(ok=True)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.post("/api/restart/<room_id>")
def restart(room_id):
    try:
        game.restart(room_id, session.get("player_id"))
        return jsonify(ok=True)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
