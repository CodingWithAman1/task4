import hmac
import json
import os
import random
import re
import secrets
import urllib.error
import urllib.request
import uuid
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

DEFAULT_MOVES = ["Rock", "Paper", "Scissors"]
NICE_NAMES = [
    "Osiris", "Fire", "Borg", "Valkyrie", "Nebula", "Titan",
    "Phoenix", "Kraken", "Zephyr", "Aegis", "Solstice", "Vortex",
    "Onyx", "Hydra", "Mirage", "Nova", "Chronos", "Apex",
    "Cipher", "Lotus", "Eclipse", "Tempest", "Ember", "Frost",
    "Aether", "Atlas", "Cobalt", "Draco", "Griffin", "Helios",
    "Hyperion", "Icarus", "Kestrel", "Leviathan", "Mantis", "Monolith",
    "Nexus", "Obsidian", "Orion", "Paladin", "Phantom", "Polaris",
    "Quasar", "Raven", "Rift", "Sable", "Seraph", "Shadow",
    "Shogun", "Spectre", "Sphinx", "Storm", "Stratos", "Talon",
    "Thunder", "Umbra", "Vanguard", "Viper", "Warden", "Wraith",
    "Zenith",
]
NAME_PREFIXES = [
    "Solar", "Lunar", "Astral", "Iron", "Cyber", "Void",
    "Crimson", "Silver", "Apex", "Prime", "Storm", "Gilded",
    "Elder", "Frost", "Ember", "Arcane",
]
NAME_SUFFIXES = [
    "Blade", "Drake", "Pulse", "Guard", "Fang", "Core",
    "Spark", "Spire", "Crest", "Star", "Shard", "Crown",
    "Claw", "Wave", "Rune", "Helm",
]
ROUNDS = {}
MAX_ROUNDS = 10_000
MAX_MOVES = 999
MAX_NAME_LENGTH = 30


def make_hmac(key, message):
    return hmac.digest(key.encode(), message.encode(), "sha256").hex()


def check_winner(moves, user_move, comp_move):
    if user_move == comp_move:
        return "draw"
    n = len(moves)
    diff = (moves.index(user_move) - moves.index(comp_move)) % n
    return "win" if diff <= (n - 1) // 2 else "lose"


def is_valid_moves(moves):
    if not isinstance(moves, list) or len(moves) > MAX_MOVES:
        return False
    if any(not isinstance(m, str) or len(m) > MAX_NAME_LENGTH for m in moves):
        return False
    cleaned = [m.strip() for m in moves if m.strip()]
    is_odd = len(cleaned) >= 3 and len(cleaned) % 2 == 1
    is_unique = len({m.lower() for m in cleaned}) == len(cleaned)
    return is_odd and is_unique and len(cleaned) == len(moves)


def format_list(items):
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def generate_nice_names(existing_lower, count):
    pool = [name for name in NICE_NAMES if name.lower() not in existing_lower]
    random.shuffle(pool)
    chosen = []
    used = set(existing_lower)

    for name in pool:
        if len(chosen) >= count:
            break
        chosen.append(name)
        used.add(name.lower())

    combos = [
        f"{prefix} {suffix}"
        for prefix in NAME_PREFIXES
        for suffix in NAME_SUFFIXES
        if f"{prefix} {suffix}".lower() not in used
        and len(f"{prefix} {suffix}") <= MAX_NAME_LENGTH
    ]
    random.shuffle(combos)

    for name in combos:
        if len(chosen) >= count:
            break
        chosen.append(name)
        used.add(name.lower())

    suffix_num = 2
    while len(chosen) < count:
        candidate = f"{random.choice(NICE_NAMES)} {suffix_num}"
        if len(candidate) <= MAX_NAME_LENGTH and candidate.lower() not in used:
            chosen.append(candidate)
            used.add(candidate.lower())
        else:
            suffix_num += 1

    return chosen


def find_mentioned_moves(text, moves):
    found = []
    remaining = text.lower()
    for m in sorted(moves, key=len, reverse=True):
        match = re.search(rf"(?<!\w){re.escape(m.lower())}(?!\w)", remaining)
        if match:
            found.append((match.start(), m))
            start, end = match.span()
            remaining = remaining[:start] + " " * (end - start) + remaining[end:]
    return [m for _, m in sorted(found)]


def ask_bot(question, moves):
    n = len(moves)
    half = (n - 1) // 2
    beats = {m: [moves[(i - s) % n] for s in range(1, half + 1)] for i, m in enumerate(moves)}
    loses_to = {m: [moves[(i + s) % n] for s in range(1, half + 1)] for i, m in enumerate(moves)}
    rules_text = "\n".join(
        f"- {m}: beats {format_list(beats[m])}; loses to {format_list(loses_to[m])}"
        for m in moves
    )

    key = os.environ.get("GEMINI_API_KEY")
    if key:
        try:
            mentioned = find_mentioned_moves(question, moves)
            facts = []
            if len(mentioned) >= 2:
                m1, m2 = mentioned[0], mentioned[1]
                res = check_winner(moves, m1, m2)
                if res == "win":
                    facts.append(f"Verified matchup: {m1} beats {m2}.")
                elif res == "lose":
                    facts.append(f"Verified matchup: {m2} beats {m1} ({m1} loses to {m2}).")
                else:
                    facts.append(f"Verified matchup: {m1} and {m2} draw.")
            for m in mentioned[:3]:
                facts.append(
                    f"Verified for {m}: {format_list(loses_to[m])} {'beats' if len(loses_to[m]) == 1 else 'beat'} {m}; {m} beats {format_list(beats[m])}."
                )
            facts_block = ("\n" + "\n".join(facts)) if facts else ""
            prompt = (
                f"You are the concise AI help assistant for a non-transitive Rock-Paper-Scissors game.\n"
                f"Active moves in order ({n} total): {', '.join(moves)}.\n"
                f"Exact rules:\n{rules_text}{facts_block}\n"
                f"Each move beats {half} moves, loses to {half} moves, and ties itself.\n"
                f"The game is fair via HMAC-SHA256 pre-commitment, so the optimal strategy is uniform random choice (1/{n} per move).\n"
                f"Handle typos naturally, trust the verified facts above, answer in plain text without markdown formatting, and keep replies brief.\n"
                f"User question: {question}"
            )
            model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                answer = body["candidates"][0]["content"]["parts"][0]["text"].strip()
                if answer:
                    return answer
        except urllib.error.HTTPError as e:
            print("Gemini error:", e, e.read().decode("utf-8", "replace"))
        except Exception as e:
            print("Gemini error:", e)

    q = question.lower().strip()
    mentioned = find_mentioned_moves(question, moves)

    strategy_terms = (
        "strategy", "best", "bets", "optimal", "advice",
        "tip", "tips", "how to win", "odds", "probability", "chance",
    )
    if any(term in q for term in strategy_terms):
        chance = round(100 / n, 1)
        return (
            f"The best possible strategy is to pick uniformly at random ({chance}% per move). "
            f"Every move beats {half} other {'move' if half == 1 else 'moves'} and loses to {half}, "
            f"so the game is completely symmetric and non-transitive—no single move has an advantage."
        )

    if "fair" in q or "hmac" in q or "cheat" in q:
        return (
            "Before you pick, the server locks in its move using HMAC-SHA256 with a random 256-bit secret key "
            "and shows you the hash. After you play, it reveals the move and key so your browser can verify "
            "that HMAC-SHA256(key, computer_move) matches the original hash."
        )

    if len(mentioned) >= 2:
        m1, m2 = mentioned[0], mentioned[1]
        res = check_winner(moves, m1, m2)
        yes_no = bool(re.search(r"\b(does|can|will|would|is|do)\b", q))
        asks_lose = bool(re.search(r"\b(lose|loses|beaten|defeated|weak)\b", q))
        asks_draw = bool(re.search(r"\b(draw|tie|ties)\b", q))

        if asks_draw:
            if res == "draw":
                return f"Yes, {m1} and {m2} draw."
            winner, loser = (m1, m2) if res == "win" else (m2, m1)
            return f"No, {winner} beats {loser}."

        if asks_lose:
            if res == "lose":
                return f"Yes, {m1} loses to {m2} ({m2} beats {m1})." if yes_no else f"{m1} loses to {m2}."
            if res == "win":
                return f"No, {m1} actually beats {m2}." if yes_no else f"{m1} beats {m2}."
            return f"{m1} and {m2} end in a draw."

        if res == "win":
            return f"Yes, {m1} beats {m2}." if yes_no else f"{m1} beats {m2}."
        if res == "lose":
            return f"No, {m2} beats {m1}." if yes_no else f"{m2} beats {m1}."
        return f"{m1} and {m2} tie (draw)."

    if len(mentioned) == 1:
        m = mentioned[0]
        winners_against = loses_to[m]
        beaten_by = beats[m]
        verb_winners = "beats" if len(winners_against) == 1 else "beat"
        asks_what_it_beats = bool(
            re.search(
                rf"\b{re.escape(m.lower())}\b.*\b(beat|beats|defeat|defeats|win|wins|strong|kill|crush)\b",
                q,
            )
            or re.search(rf"\b(lose|loses|weak)\b.*\bto\b.*\b{re.escape(m.lower())}\b", q)
        )
        asks_what_beats_it = bool(
            re.search(rf"\b(against|counter|counters|beat|beats|win|wins|defeat|defeats|stop|kill)\b.*\b{re.escape(m.lower())}\b", q)
            or re.search(rf"\b{re.escape(m.lower())}\b.*\b(lose|loses|weak|beaten|defeated)\b", q)
        )
        if asks_what_it_beats and not asks_what_beats_it:
            return f"{m} beats {format_list(beaten_by)}. (It loses to {format_list(winners_against)}.)"
        return f"{format_list(winners_against)} {verb_winners} {m}. ({m} beats {format_list(beaten_by)}.)"

    if any(term in q for term in ("how many", "list moves", "what moves", "active moves")):
        return f"There are {n} active moves: {format_list(moves)}. Each beats {half} and loses to {half}."

    if n <= 13:
        return f"Current rules ({n} moves):\n{rules_text}"

    sample = "\n".join(f"- {m} beats {format_list(beats[m][:3])} (+{half - 3} more)" for m in moves[:6])
    return (
        f"There are {n} active moves where each beats {half} moves and loses to {half}.\n"
        f"Preview:\n{sample}\nAsk about any specific move or matchup for exact results."
    )


@app.route("/")
def index():
    return render_template("index.html", default_moves=DEFAULT_MOVES)


@app.route("/api/round/start", methods=["POST"])
def start_round():
    data = request.get_json(silent=True) or {}
    moves = data.get("moves", DEFAULT_MOVES)
    if not is_valid_moves(moves):
        return jsonify({"error": "Need an odd number of unique moves (3 or more)."}), 400

    cleaned_moves = [m.strip() for m in moves]
    round_id = str(uuid.uuid4())
    comp_move = secrets.choice(cleaned_moves)
    secret_key = secrets.token_hex(32)
    digest = make_hmac(secret_key, comp_move)

    if len(ROUNDS) >= MAX_ROUNDS:
        ROUNDS.pop(next(iter(ROUNDS)), None)

    ROUNDS[round_id] = {
        "moves": cleaned_moves,
        "computer_move": comp_move,
        "secret_key": secret_key,
        "hmac": digest,
    }
    return jsonify({"round_id": round_id, "hmac": digest, "moves": cleaned_moves})


@app.route("/api/round/play", methods=["POST"])
def play_round():
    data = request.get_json(silent=True) or {}
    round_id = data.get("round_id")
    if not isinstance(round_id, str):
        return jsonify({"error": "Invalid round or move."}), 400

    round_data = ROUNDS.pop(round_id, None)
    user_move = data.get("user_move")

    if not round_data or user_move not in round_data["moves"]:
        return jsonify({"error": "Invalid round or move."}), 400

    result = check_winner(round_data["moves"], user_move, round_data["computer_move"])
    return jsonify({
        "result": result,
        "user_move": user_move,
        "computer_move": round_data["computer_move"],
        "secret_key": round_data["secret_key"],
        "hmac": round_data["hmac"],
    })


@app.route("/api/verify", methods=["POST"])
def verify_round():
    data = request.get_json(silent=True) or {}
    secret_key = data.get("secret_key", "")
    computer_move = data.get("computer_move", "")
    expected_hmac = data.get("hmac", "")
    if not all(isinstance(v, str) for v in (secret_key, computer_move, expected_hmac)):
        return jsonify({"error": "Invalid verification payload."}), 400
    computed = make_hmac(secret_key, computer_move)
    valid = hmac.compare_digest(computed, expected_hmac)
    return jsonify({"valid": valid, "computed_hmac": computed})


@app.route("/api/generate-names", methods=["POST"])
def generate_names():
    data = request.get_json(silent=True) or {}
    raw_existing = data.get("existing_moves", [])
    if not isinstance(raw_existing, list):
        return jsonify({"error": "existing_moves must be a list."}), 400
    existing = {m.strip().lower() for m in raw_existing if isinstance(m, str) and m.strip()}
    try:
        count = int(data.get("count", 2))
    except (TypeError, ValueError, OverflowError):
        return jsonify({"error": "Count must be a number."}), 400
    count = max(0, min(count, MAX_MOVES))
    return jsonify({"names": generate_nice_names(existing, count)})


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    question = data.get("question", "")
    moves = data.get("moves", DEFAULT_MOVES)
    if not isinstance(question, str) or not question.strip() or not is_valid_moves(moves):
        return jsonify({"error": "Invalid question or moves."}), 400
    cleaned_moves = [m.strip() for m in moves]
    return jsonify({"answer": ask_bot(question.strip(), cleaned_moves)})


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
