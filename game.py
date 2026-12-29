"""Состояние и правила режима «Цепочка»."""
import secrets, string, time, random
from data import QUESTIONS, resolve_word, rarity_label, calculate_score, record_answer

TURN_SECONDS = 25
MAX_PLAYERS = 8
MAX_ROUNDS = 10

class Game:
    def __init__(self):
        self.rooms = {}

    def create(self, nickname):
        room_id = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(5))
        player_id = secrets.token_hex(8)
        questions = list(QUESTIONS)
        random.shuffle(questions)
        self.rooms[room_id] = {
            "host": player_id,
            "players": [{"id": player_id, "nickname": nickname, "score": 0}],
            "status": "lobby", "round": 1, "turn": 0, "question": None,
            "question_order": questions, "word": None, "frequency": None,
            "result": None, "history": [], "deadline": None
        }
        return room_id, player_id

    def _room(self, room_id):
        room = self.rooms.get(room_id)
        if not room:
            raise ValueError("Комната не найдена. Возможно, сервер перезапускался.")
        return room

    def _host(self, room, player_id):
        if room["host"] != player_id:
            raise ValueError("Это действие может выполнить создатель комнаты.")

    def join(self, room_id, nickname):
        room = self._room(room_id)
        if room["status"] != "lobby":
            raise ValueError("Игра уже началась.")
        if len(room["players"]) >= MAX_PLAYERS:
            raise ValueError(f"В комнате максимум {MAX_PLAYERS} игроков.")
        if not nickname.strip():
            raise ValueError("Введите ник.")
        if any(p["nickname"].casefold() == nickname.casefold() for p in room["players"]):
            raise ValueError("Такой ник уже занят.")
        player_id = secrets.token_hex(8)
        room["players"].append({"id": player_id, "nickname": nickname, "score": 0})
        return player_id

    def start(self, room_id, player_id):
        room = self._room(room_id)
        self._host(room, player_id)
        if len(room["players"]) < 2:
            raise ValueError("Для начала нужны хотя бы два игрока.")
        if room["status"] == "lobby":
            room["status"] = "playing"
            self._start_round(room)

    def _start_round(self, room):
        # Вопросы идут по заранее перемешанному списку без повторов.
        question_index = (room["round"] - 1) % len(room["question_order"])
        room["question"] = room["question_order"][question_index]
        room["turn"] = 0
        room["word"] = None
        room["frequency"] = None
        room["result"] = None
        room["deadline"] = time.time() + TURN_SECONDS

    def answer(self, room_id, player_id, raw_answer):
        room = self._room(room_id)
        if room["status"] != "playing":
            raise ValueError("Игра сейчас не принимает ответы.")
        current = room["players"][room["turn"] % len(room["players"])]
        if current["id"] != player_id:
            raise ValueError("Сейчас ход другого игрока.")
        if room["result"] is not None:
            raise ValueError("Этот ход уже завершён.")
        answer = raw_answer.strip()
        if answer == "/skip":
            room["result"] = {"valid": False, "message": "Ход пропущен.", "score": 0}
            return room["result"]
        if answer == "/hint":
            return {"hint": "Категория: " + room["question"]["category"]}
        if not answer:
            raise ValueError("Пустой ответ нельзя отправить.")
        if time.time() > room["deadline"]:
            room["result"] = {"valid": False, "message": "Время вышло.", "score": 0}
            return room["result"]

        found = resolve_word(room["question"]["category"], answer)
        if not found:
            return {"valid": False, "message": "Слово не найдено в словаре этой категории. Случайные наборы букв не принимаются.", "score": 0}
        canonical, frequency, corrected = found
        if room["word"] and (canonical.casefold() == room["word"].casefold() or frequency >= room["frequency"]):
            return {"valid": False, "message": "Нужно назвать другое, более редкое слово.", "score": 0}
        score = calculate_score(canonical, frequency)
        current["score"] += score
        room["word"], room["frequency"] = canonical, frequency
        record_answer(room["question"]["category"], canonical)
        room["history"].append({
            "round": room["round"], "nickname": current["nickname"],
            "word": canonical, "score": score, "rarity": rarity_label(frequency)
        })
        room["result"] = {
            "valid": True, "word": canonical, "score": score,
            "rarity": rarity_label(frequency), "corrected": corrected,
            "message": f"Принято: {canonical}" + (f" (опечатка исправлена)" if corrected else "")
        }
        return room["result"]

    def next(self, room_id, player_id):
        room = self._room(room_id)
        self._host(room, player_id)
        if room["status"] != "playing" or room["result"] is None:
            raise ValueError("Сначала должен завершиться текущий ход.")
        room["turn"] += 1
        if room["turn"] >= len(room["players"]):
            room["round"] += 1
            if room["round"] > MAX_ROUNDS:
                room["status"] = "finished"
                room["deadline"] = None
                return
            self._start_round(room)
        else:
            room["result"] = None
            room["deadline"] = time.time() + TURN_SECONDS

    def restart(self, room_id, player_id):
        room = self._room(room_id)
        self._host(room, player_id)
        questions = list(QUESTIONS)
        random.shuffle(questions)
        room.update(status="lobby", round=1, turn=0, question=None,
                    question_order=questions, word=None, frequency=None,
                    result=None, history=[], deadline=None)
        for player in room["players"]:
            player["score"] = 0

    def state(self, room_id, player_id):
        room = self._room(room_id)
        if not any(p["id"] == player_id for p in room["players"]):
            raise ValueError("Вы не состоите в этой комнате.")
        current = room["players"][room["turn"] % len(room["players"])] if room["status"] == "playing" else None
        remaining = max(0, int(room["deadline"] - time.time())) if room["deadline"] else 0
        return {
            "room_id": room_id, "status": room["status"],
            "players": [{"nickname": p["nickname"], "score": p["score"], "is_you": p["id"] == player_id} for p in room["players"]],
            "is_host": room["host"] == player_id,
            "question": room["question"], "round": min(room["round"], MAX_ROUNDS),
            "max_rounds": MAX_ROUNDS, "current_player": current["nickname"] if current else None,
            "is_my_turn": bool(current and current["id"] == player_id),
            "turn_result": room["result"], "current_word": room["word"],
            "current_rarity": rarity_label(room["frequency"]) if room["frequency"] is not None else None,
            "remaining": remaining, "history": room["history"],
            "total_score": sum(p["score"] for p in room["players"])
        }
