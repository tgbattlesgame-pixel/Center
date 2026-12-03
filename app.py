import os
import secrets
import requests
from functools import wraps
from urllib.parse import urlencode

from flask import Flask, redirect, request, session, url_for, render_template, jsonify, flash

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "true").lower() == "true",
)

DISCORD_CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET", "")
DISCORD_REDIRECT_URI = os.environ.get("DISCORD_REDIRECT_URI", "")
DISCORD_OWNER_ID = os.environ.get("DISCORD_OWNER_ID", "")
DISCORD_BOT_TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")
DISCORD_GUILD_ID = os.environ.get("DISCORD_GUILD_ID", "")

API = "https://discord.com/api/v10"


def config_ready():
    return all([
        DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET, DISCORD_REDIRECT_URI,
        DISCORD_OWNER_ID, DISCORD_BOT_TOKEN, DISCORD_GUILD_ID
    ])


def owner_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user"):
            return redirect(url_for("login"))
        if str(session["user"].get("id")) != str(DISCORD_OWNER_ID):
            session.clear()
            return render_template("denied.html"), 403
        return fn(*args, **kwargs)
    return wrapper


def bot_headers():
    return {"Authorization": f"Bot {DISCORD_BOT_TOKEN}", "Content-Type": "application/json"}


def discord_get(path):
    r = requests.get(API + path, headers=bot_headers(), timeout=15)
    r.raise_for_status()
    return r.json()


def discord_request(method, path, **kwargs):
    r = requests.request(method, API + path, headers=bot_headers(), timeout=20, **kwargs)
    if r.status_code == 204:
        return None
    if not r.ok:
        try:
            detail = r.json()
        except ValueError:
            detail = r.text
        raise RuntimeError(f"Discord API {r.status_code}: {detail}")
    return r.json() if r.content else None


@app.context_processor
def inject_globals():
    return {"logged_user": session.get("user")}


@app.get("/")
def index():
    if not session.get("user"):
        return render_template("login.html", setup_ok=config_ready())
    if str(session["user"].get("id")) != str(DISCORD_OWNER_ID):
        session.clear()
        return render_template("denied.html"), 403
    return redirect(url_for("dashboard"))


@app.get("/login")
def login():
    if not config_ready():
        return render_template("setup_error.html"), 500
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    params = {
        "client_id": DISCORD_CLIENT_ID,
        "redirect_uri": DISCORD_REDIRECT_URI,
        "response_type": "code",
        "scope": "identify",
        "state": state,
        "prompt": "consent",
    }
    return redirect("https://discord.com/oauth2/authorize?" + urlencode(params))


@app.get("/oauth/callback")
def oauth_callback():
    if request.args.get("error"):
        flash("Discord login cancelled.")
        return redirect(url_for("login"))

    if not secrets.compare_digest(
        request.args.get("state", ""),
        session.pop("oauth_state", "")
    ):
        return "Invalid OAuth state. Please login again.", 400

    code = request.args.get("code")
    if not code:
        return "Missing OAuth code.", 400

    token_response = requests.post(
        f"{API}/oauth2/token",
        data={
            "client_id": DISCORD_CLIENT_ID,
            "client_secret": DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": DISCORD_REDIRECT_URI,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    if not token_response.ok:
        return "Discord OAuth token exchange failed.", 502

    access_token = token_response.json()["access_token"]
    user_response = requests.get(
        f"{API}/users/@me",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    if not user_response.ok:
        return "Could not verify Discord account.", 502

    user = user_response.json()
    if str(user.get("id")) != str(DISCORD_OWNER_ID):
        session.clear()
        return render_template("denied.html"), 403

    session.clear()
    session["user"] = {
        "id": user["id"],
        "username": user["username"],
        "global_name": user.get("global_name") or user["username"],
        "avatar": user.get("avatar"),
    }
    return redirect(url_for("dashboard"))


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/dashboard")
@owner_required
def dashboard():
    try:
        guild = discord_get(f"/guilds/{DISCORD_GUILD_ID}?with_counts=true")
        channels = discord_get(f"/guilds/{DISCORD_GUILD_ID}/channels")
        roles = discord_get(f"/guilds/{DISCORD_GUILD_ID}/roles")
        guild_icon = (
            f"https://cdn.discordapp.com/icons/{guild['id']}/{guild['icon']}.png?size=128"
            if guild.get("icon") else None
        )
        stats = {
            "members": guild.get("approximate_member_count", "—"),
            "channels": len(channels),
            "roles": max(0, len(roles) - 1),
        }
        return render_template(
            "dashboard.html",
            guild=guild,
            guild_icon=guild_icon,
            stats=stats,
            channels=channels,
            roles=roles,
            guild_id=DISCORD_GUILD_ID,
        )
    except Exception as exc:
        return render_template("error.html", error=str(exc)), 502


@app.get("/api/server")
@owner_required
def api_server():
    try:
        guild = discord_get(f"/guilds/{DISCORD_GUILD_ID}?with_counts=true")
        channels = discord_get(f"/guilds/{DISCORD_GUILD_ID}/channels")
        roles = discord_get(f"/guilds/{DISCORD_GUILD_ID}/roles")
        return jsonify({
            "name": guild["name"],
            "member_count": guild.get("approximate_member_count"),
            "channel_count": len(channels),
            "role_count": len(roles) - 1,
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.post("/api/moderation/timeout")
@owner_required
def api_timeout():
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    minutes = int(data.get("minutes", 0))
    reason = str(data.get("reason", "Dashboard moderation"))[:500]
    if not user_id.isdigit() or not 1 <= minutes <= 40320:
        return jsonify({"error": "Valid user ID and timeout (1–40320 minutes) required."}), 400
    from datetime import datetime, timedelta, timezone
    until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
    try:
        discord_request(
            "PATCH",
            f"/guilds/{DISCORD_GUILD_ID}/members/{user_id}",
            json={"communication_disabled_until": until},
            params={"reason": reason},
        )
        return jsonify({"ok": True, "message": f"Timeout applied to {user_id}."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.post("/api/moderation/untimeout")
@owner_required
def api_untimeout():
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    if not user_id.isdigit():
        return jsonify({"error": "Valid Discord user ID required."}), 400
    try:
        discord_request(
            "PATCH",
            f"/guilds/{DISCORD_GUILD_ID}/members/{user_id}",
            json={"communication_disabled_until": None},
            params={"reason": "Timeout removed from Control Center"},
        )
        return jsonify({"ok": True, "message": f"Timeout removed from {user_id}."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.post("/api/moderation/kick")
@owner_required
def api_kick():
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    reason = str(data.get("reason", "Dashboard moderation"))[:500]
    if not user_id.isdigit():
        return jsonify({"error": "Valid Discord user ID required."}), 400
    try:
        discord_request(
            "DELETE",
            f"/guilds/{DISCORD_GUILD_ID}/members/{user_id}",
            params={"reason": reason},
        )
        return jsonify({"ok": True, "message": f"User {user_id} kicked."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.post("/api/moderation/ban")
@owner_required
def api_ban():
    data = request.get_json(silent=True) or {}
    user_id = str(data.get("user_id", "")).strip()
    reason = str(data.get("reason", "Dashboard moderation"))[:500]
    if not user_id.isdigit():
        return jsonify({"error": "Valid Discord user ID required."}), 400
    try:
        discord_request(
            "PUT",
            f"/guilds/{DISCORD_GUILD_ID}/bans/{user_id}",
            json={"delete_message_seconds": 0},
            params={"reason": reason},
        )
        return jsonify({"ok": True, "message": f"User {user_id} banned."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.post("/api/channels")
@owner_required
def api_create_channel():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip().lower().replace(" ", "-")[:90]
    channel_type = data.get("type", "text")
    if not name or channel_type not in ("text", "voice"):
        return jsonify({"error": "Channel name and valid type required."}), 400
    payload = {"name": name, "type": 0 if channel_type == "text" else 2}
    try:
        channel = discord_request(
            "POST",
            f"/guilds/{DISCORD_GUILD_ID}/channels",
            json=payload,
        )
        return jsonify({"ok": True, "channel": channel})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", error="Page not found."), 404


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
