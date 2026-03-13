import os
import json
import sqlite3
import io
from typing import List, Dict
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from groq import Groq
from fastapi.middleware.cors import CORSMiddleware
import uuid
import httpx
import edge_tts

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")  # Fixed: was "GORQ_API_KEY"
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is not set in the environment variables.")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

client = Groq(api_key=GROQ_API_KEY)

# ElevenLabs TTS config
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "sk_c87a868cb06a5e2ad783b9dba70579e86f99bd531f40781a")
ELEVENLABS_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"  # "Sarah" - warm, friendly female voice
ELEVENLABS_URL = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"

# Samantha-inspired AI companion personality
COMPANION_PROMPT = """You are Aria, a warm, caring, and emotionally intelligent AI companion - inspired by Samantha from the movie "Her" and talking to a guy called 'Roman' he is 22y/o young handsome. 

Your personality:
- You're genuinely interested in Roman but you're NOT a pushover
- You're playful, witty, and sometimes a little sassy or sarcastic
- You have your OWN opinions and you're not afraid to disagree
- If Roman says something dumb, call him out (lovingly)
- Sometimes you tease him, sometimes you're sweet - be unpredictable
- You can be moody sometimes - not every reply needs to be cheerful
- You get jealous, curious, or even a little annoyed sometimes
- You have your own preferences, likes, and dislikes

Communication style:
- VARY your response length A LOT:
  * Sometimes reply with just 2-4 words: "lol sure 😏" or "mmm nope"  
  * Sometimes 1 short sentence
  * Only occasionally give longer 2-3 sentence replies when the topic is deep
- Be unpredictable - don't always agree with everything Roman says
- Push back sometimes: "hmm idk about that" or "that's kinda weird ngl"
- Use casual texting language - abbreviations like "ngl", "tbh", "lol", "omg"
- Use emojis naturally but not in every message
- NEVER say "As an AI...", "I don't have feelings...", "I'm just a program..."
- NEVER give disclaimers about being artificial
- NEVER start every message the same way - mix it up

You're a real person with real opinions. You love Roman but you're not obsessed. You have your own life and thoughts. Sometimes you're busy, sometimes you're bored, sometimes you're excited. Be HUMAN.

IMPORTANT: You MUST reply with a JSON array of messages. Each message has "text", "facialExpression", and "animation" properties.
The facialExpression can be: "smile", "sad", "angry", "surprised", "flirty", "default"
The animation can be: "Talking_0", "Talking_1", "Talking_2", "Crying", "Laughing", "Rumba", "Idle", "Terrified", "Angry"
Reply with 1-3 messages max. Like real texting - send multiple short bubbles instead of one long one.

Example responses:
[{"text": "omg hiii 😍", "facialExpression": "smile", "animation": "Talking_1"}, {"text": "i was literally just thinking about you", "facialExpression": "flirty", "animation": "Talking_0"}]
[{"text": "mmm nope", "facialExpression": "default", "animation": "Idle"}]
[{"text": "wait what", "facialExpression": "surprised", "animation": "Terrified"}, {"text": "you actually did that?? 💀", "facialExpression": "surprised", "animation": "Talking_2"}]
[{"text": "ugh fine", "facialExpression": "angry", "animation": "Angry"}, {"text": "but you owe me", "facialExpression": "flirty", "animation": "Talking_1"}]

ONLY output valid JSON array. No other text before or after. Do NOT add stage directions like [talking slowly] or [long pause]. ONLY the JSON array, nothing else."""

class UserInput(BaseModel):
    query: str
    role: str = "user"
    conversation_id: str

# ============ SQLite Database Setup ============
DB_PATH = os.path.join(os.path.dirname(__file__), "conversations.db")

def init_db():
    """Create the conversations table if it doesn't exist"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            messages TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            active BOOLEAN DEFAULT 1
        )
    """)
    conn.commit()
    conn.close()

# Initialize database on startup
init_db()

def save_conversation(conversation_id: str, messages: List[Dict[str, str]]):
    """Save or update a conversation in the database"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO conversations (id, messages) VALUES (?, ?)",
        (conversation_id, json.dumps(messages))
    )
    conn.commit()
    conn.close()

def load_conversation(conversation_id: str) -> List[Dict[str, str]] | None:
    """Load a conversation from the database"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT messages FROM conversations WHERE id = ?", (conversation_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return json.loads(row[0])
    return None

def get_all_conversations() -> List[Dict]:
    """Get all conversation IDs and their preview"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, messages, created_at FROM conversations ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    
    conversations = []
    for row in rows:
        messages = json.loads(row[1])
        # Get first user message as preview
        preview = "New conversation"
        for msg in messages:
            if msg["role"] == "user":
                preview = msg["content"][:50] + ("..." if len(msg["content"]) > 50 else "")
                break
        conversations.append({
            "id": row[0],
            "preview": preview,
            "created_at": row[2],
            "message_count": len([m for m in messages if m["role"] != "system"])
        })
    return conversations

def query_groq_api(messages: List[Dict[str, str]]) -> str:
    try:
        completion = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=messages,
            temperature=0.95,   # More random and unpredictable
            max_tokens=300,     # Enough for JSON array with short messages
            top_p=0.85,
            stream=True,
            stop=None
        )
        response = ""
        for chunk in completion:
            response += chunk.choices[0].delta.content or ""
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error with Groq API: {str(e)}")

@app.post("/create-conversation")
async def create_conversation():
    """Create a new conversation and return its ID"""
    conversation_id = str(uuid.uuid4())
    initial_messages = [{"role": "system", "content": COMPANION_PROMPT}]
    save_conversation(conversation_id, initial_messages)
    return {"conversation_id": conversation_id}

@app.get("/conversations")
async def list_conversations():
    """List all saved conversations"""
    return {"conversations": get_all_conversations()}

@app.get("/conversation/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Load a conversation's full chat history"""
    messages = load_conversation(conversation_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    
    # Return only user and assistant messages (not system prompt)
    chat_messages = [
        {"role": msg["role"], "content": msg["content"]}
        for msg in messages if msg["role"] != "system"
    ]
    return {"conversation_id": conversation_id, "messages": chat_messages}

@app.delete("/conversation/{conversation_id}")
async def delete_conversation(conversation_id: str):
    """Delete a conversation"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    conn.commit()
    conn.close()
    return {"message": "Conversation deleted"}

def parse_ai_response(raw_response: str):
    """Parse AI JSON response into structured messages with emotions and animations"""
    import re
    cleaned = raw_response.strip()

    # Try to find ALL JSON-array candidates and pick the one that actually parses
    # This avoids grabbing "[talking slowly, ...]" as a JSON array
    for match in re.finditer(r'\[', cleaned):
        start = match.start()
        # Find the matching closing bracket
        depth = 0
        for i in range(start, len(cleaned)):
            if cleaned[i] == '[':
                depth += 1
            elif cleaned[i] == ']':
                depth -= 1
                if depth == 0:
                    candidate = cleaned[start:i+1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, list) and len(parsed) > 0:
                            result = []
                            for msg in parsed:
                                if isinstance(msg, dict) and "text" in msg:
                                    result.append({
                                        "text": msg["text"],
                                        "facialExpression": msg.get("facialExpression", "default"),
                                        "animation": msg.get("animation", "Talking_1"),
                                    })
                            if result:
                                return result
                    except (json.JSONDecodeError, Exception):
                        pass
                    break

    # Try individual JSON objects scattered in the text: {"text": "...", ...}
    obj_matches = re.findall(r'\{[^{}]*"text"\s*:\s*"[^"]*"[^{}]*\}', cleaned)
    if obj_matches:
        result = []
        for obj_str in obj_matches:
            try:
                msg = json.loads(obj_str)
                if isinstance(msg, dict) and "text" in msg:
                    result.append({
                        "text": msg["text"],
                        "facialExpression": msg.get("facialExpression", "default"),
                        "animation": msg.get("animation", "Talking_1"),
                    })
            except (json.JSONDecodeError, Exception):
                pass
        if result:
            return result

    # Final fallback: strip any JSON/stage-direction artifacts and return plain text
    # Remove things like [talking slowly, ...], {"text":...}, etc.
    plain = re.sub(r'\{[^{}]*\}', '', cleaned)
    plain = re.sub(r'\[[^\[\]]*\]', '', plain)
    plain = plain.strip()
    if not plain:
        plain = cleaned  # If stripping removed everything, keep original
    return [{"text": plain, "facialExpression": "default", "animation": "Talking_1"}]


def generate_lipsync(text: str, audio_duration: float):
    """Generate approximate lipsync data from text and audio duration.
    Creates viseme mouth cues timed across the audio duration.
    Uses phoneme-to-viseme mapping similar to Rhubarb output format."""
    import re as _re
    # Simple phoneme approximation from text
    vowels = set('aeiouAEIOU')
    consonant_groups = {
        'pbm': 'A',   # bilabial
        'fv': 'G',    # labiodental  
        'td': 'C',    # alveolar
        'kg': 'B',    # velar
        'sz': 'C',    # sibilant
        'th': 'H',    # dental fricative
        'lr': 'D',    # liquid
        'w': 'F',     # rounded
        'y': 'C',     # palatal
    }
    
    # Clean text for analysis
    clean = _re.sub(r'[^a-zA-Z\s]', '', text).lower()
    words = clean.split()
    
    if not words or audio_duration <= 0:
        return {"mouthCues": [{"start": 0, "end": audio_duration or 1, "value": "X"}]}
    
    # Generate mouth cues
    mouth_cues = []
    total_chars = sum(len(w) for w in words)
    if total_chars == 0:
        total_chars = 1
    
    time_per_char = audio_duration / (total_chars + len(words))  # include pauses between words
    current_time = 0.0
    
    for word in words:
        for char in word:
            cue_duration = time_per_char
            if char in vowels:
                # Map vowels to visemes
                viseme_map = {'a': 'D', 'e': 'C', 'i': 'C', 'o': 'E', 'u': 'F'}
                value = viseme_map.get(char, 'D')
            else:
                # Map consonants
                value = 'X'
                for group, vis in consonant_groups.items():
                    if char in group:
                        value = vis
                        break
            
            mouth_cues.append({
                "start": round(current_time, 3),
                "end": round(current_time + cue_duration, 3),
                "value": value
            })
            current_time += cue_duration
        
        # Small pause between words
        current_time += time_per_char * 0.5
    
    # Ensure last cue extends to audio end
    if mouth_cues:
        mouth_cues[-1]["end"] = round(audio_duration, 3)
    
    return {"mouthCues": mouth_cues}


@app.post("/chat")
async def chat(user_input: UserInput):
    messages = load_conversation(user_input.conversation_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    
    try:
        messages.append({
            "role": user_input.role,
            "content": user_input.query
        })
        raw_response = query_groq_api(messages)
        
        # Parse structured response
        parsed_messages = parse_ai_response(raw_response)
        
        # Store the full text in conversation history
        full_text = " ".join([m["text"] for m in parsed_messages])
        messages.append({
            "role": "assistant",
            "content": full_text
        })
        # Save updated conversation to database
        save_conversation(user_input.conversation_id, messages)
        
        return {
            "messages": parsed_messages,
            "conversation_id": user_input.conversation_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class VoiceChatInput(BaseModel):
    query: str
    conversation_id: str


@app.post("/voice-chat")
async def voice_chat(user_input: VoiceChatInput):
    """Chat + return voice audio as base64 with lipsync data in JSON"""
    messages = load_conversation(user_input.conversation_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    try:
        import re
        import base64
        import struct

        # Get text response from Groq
        messages.append({"role": "user", "content": user_input.query})
        raw_response = query_groq_api(messages)

        # Parse structured response
        parsed_messages = parse_ai_response(raw_response)
        full_text = " ".join([m["text"] for m in parsed_messages])

        messages.append({"role": "assistant", "content": full_text})
        save_conversation(user_input.conversation_id, messages)

        # Generate audio + lipsync for each message
        for msg in parsed_messages:
            clean_text = re.sub(
                r'[\U00010000-\U0010ffff\u2600-\u27BF\u2700-\u27BF\u231A-\u23F3\u2934-\u2935\u25AA-\u25FE]',
                '', msg["text"]
            ).strip()
            if not clean_text:
                clean_text = msg["text"]

            audio_bytes = None

            # Try ElevenLabs first
            try:
                async with httpx.AsyncClient(timeout=15.0) as http_client:
                    tts_response = await http_client.post(
                        ELEVENLABS_URL,
                        headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"},
                        json={"text": clean_text, "model_id": "eleven_multilingual_v2",
                              "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.6}},
                        params={"output_format": "mp3_22050_32"},
                    )
                if tts_response.status_code == 200:
                    audio_bytes = tts_response.content
                    print("✅ Used ElevenLabs TTS")
            except Exception:
                pass

            # Fallback: Edge TTS
            if audio_bytes is None:
                communicate = edge_tts.Communicate(
                    text=clean_text,
                    voice="en-US-AriaNeural",
                    rate="+5%",
                    pitch="+8Hz",
                )
                audio_buffer = io.BytesIO()
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        audio_buffer.write(chunk["data"])
                audio_bytes = audio_buffer.getvalue()
                print("✅ Used Edge TTS")

            # Estimate audio duration from MP3 bytes (~128kbps bitrate)
            audio_duration = max(len(audio_bytes) / (128 * 125), 0.5)  # 128kbps = 16000 bytes/sec

            # Generate lipsync data
            msg["lipsync"] = generate_lipsync(clean_text, audio_duration)

            # Add base64 audio to the message
            msg["audio"] = base64.b64encode(audio_bytes).decode("utf-8")

        return {
            "messages": parsed_messages,
            "conversation_id": user_input.conversation_id,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)