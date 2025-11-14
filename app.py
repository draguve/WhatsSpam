from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import json
import asyncio
from datetime import datetime
import threading

from database import init_db, get_db, Session as DBSession, Contact, Message, ActivityLog
from tracker import WhatsAppTracker

app = FastAPI(title="WhatsApp Tracker API")

# Initialize database
init_db()

# Global tracker instance
tracker_instance = None
tracker_lock = threading.Lock()

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                pass

manager = ConnectionManager()

# API Endpoints

@app.get("/")
async def read_root():
    return FileResponse("static/index.html")

@app.post("/api/session/login")
async def login_session(db: Session = Depends(get_db)):
    """Initialize WhatsApp session and login"""
    global tracker_instance
    
    try:
        with tracker_lock:
            if tracker_instance is None:
                tracker_instance = WhatsAppTracker(headless=False)
            
        return {
            "status": "success",
            "message": "Please scan QR code in the browser window",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/session/check")
async def check_session():
    """Check if session is logged in"""
    global tracker_instance
    
    if tracker_instance is None:
        return {"logged_in": False}
    
    try:
        is_logged = tracker_instance.is_logged_in(timegiven=5)
        return {
            "logged_in": is_logged,
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        return {"logged_in": False, "error": str(e)}

@app.post("/api/session/save")
async def save_session(session_name: str, db: Session = Depends(get_db)):
    """Save current session to file"""
    global tracker_instance
    
    if tracker_instance is None:
        raise HTTPException(status_code=400, detail="No active session")
    
    try:
        filename = f"{session_name}.ws"
        tracker_instance.store_to_file(filename)
        
        # Save to database
        db_session = DBSession(
            session_name=session_name,
            is_active=True
        )
        db.add(db_session)
        db.commit()
        
        return {
            "status": "success",
            "message": f"Session saved as {filename}",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/session/load")
async def load_session(session_name: str, db: Session = Depends(get_db)):
    """Load session from file"""
    global tracker_instance
    
    try:
        with tracker_lock:
            if tracker_instance is None:
                tracker_instance = WhatsAppTracker(headless=False)
            
            filename = f"{session_name}.ws"
            tracker_instance.load_from_file(filename)
        
        return {
            "status": "success",
            "message": f"Session {session_name} loaded",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/contacts")
async def get_contacts(db: Session = Depends(get_db)):
    """Get all contacts from database"""
    contacts = db.query(Contact).all()
    return {
        "contacts": [
            {
                "id": c.id,
                "name": c.name,
                "phone": c.phone,
                "is_tracked": c.is_tracked,
                "last_seen": c.last_seen.isoformat() if c.last_seen else None
            }
            for c in contacts
        ]
    }

@app.get("/api/contacts/chats")
async def get_all_chats():
    """Get all active chats from WhatsApp"""
    global tracker_instance
    
    if tracker_instance is None:
        raise HTTPException(status_code=400, detail="No active session")
    
    try:
        chats = tracker_instance.get_all_chats()
        return {"chats": chats}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/contacts/track")
async def track_contact(contact_name: str, db: Session = Depends(get_db)):
    """Add contact to tracking list"""
    global tracker_instance
    
    if tracker_instance is None:
        raise HTTPException(status_code=400, detail="No active session")
    
    try:
        # Add to tracker
        tracker_instance.track_contact(contact_name)
        
        # Add to database
        contact = db.query(Contact).filter(Contact.name == contact_name).first()
        if not contact:
            contact = Contact(name=contact_name, phone="", is_tracked=True)
            db.add(contact)
        else:
            contact.is_tracked = True
        db.commit()
        
        # Broadcast update
        await manager.broadcast({
            "type": "contact_tracked",
            "contact": contact_name,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        return {
            "status": "success",
            "message": f"Now tracking {contact_name}",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/contacts/untrack")
async def untrack_contact(contact_name: str, db: Session = Depends(get_db)):
    """Remove contact from tracking list"""
    global tracker_instance
    
    if tracker_instance is None:
        raise HTTPException(status_code=400, detail="No active session")
    
    try:
        tracker_instance.untrack_contact(contact_name)
        
        # Update database
        contact = db.query(Contact).filter(Contact.name == contact_name).first()
        if contact:
            contact.is_tracked = False
            db.commit()
        
        return {
            "status": "success",
            "message": f"Stopped tracking {contact_name}",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/messages/{contact_name}")
async def get_messages(contact_name: str, limit: int = 50, db: Session = Depends(get_db)):
    """Get messages for a specific contact"""
    global tracker_instance
    
    if tracker_instance is None:
        # Try to get from database
        messages = db.query(Message).filter(
            Message.contact_name == contact_name
        ).order_by(Message.timestamp.desc()).limit(limit).all()
        
        return {
            "contact": contact_name,
            "messages": [
                {
                    "text": m.message_text,
                    "type": m.message_type,
                    "timestamp": m.timestamp.isoformat()
                }
                for m in messages
            ]
        }
    
    try:
        messages = tracker_instance.get_recent_messages(contact_name, limit=limit)
        
        # Save to database
        for msg in messages:
            db_msg = Message(
                contact_name=contact_name,
                message_text=msg["text"],
                message_type=msg["type"],
                timestamp=datetime.fromisoformat(msg["timestamp"])
            )
            db.add(db_msg)
        db.commit()
        
        return {
            "contact": contact_name,
            "messages": messages
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/status/{contact_name}")
async def get_status(contact_name: str):
    """Get online/offline status of a contact"""
    global tracker_instance
    
    if tracker_instance is None:
        raise HTTPException(status_code=400, detail="No active session")
    
    try:
        status = tracker_instance.get_contact_status(contact_name)
        return status
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/export/{contact_name}")
async def export_chat(contact_name: str):
    """Export complete chat history"""
    global tracker_instance
    
    if tracker_instance is None:
        raise HTTPException(status_code=400, detail="No active session")
    
    try:
        export_data = tracker_instance.export_chat_history(contact_name)
        return export_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/stats")
async def get_stats(db: Session = Depends(get_db)):
    """Get tracking statistics"""
    total_contacts = db.query(Contact).count()
    tracked_contacts = db.query(Contact).filter(Contact.is_tracked == True).count()
    total_messages = db.query(Message).count()
    total_activities = db.query(ActivityLog).count()
    
    return {
        "total_contacts": total_contacts,
        "tracked_contacts": tracked_contacts,
        "total_messages": total_messages,
        "total_activities": total_activities,
        "timestamp": datetime.utcnow().isoformat()
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates"""
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # Echo back for now
            await websocket.send_json({
                "type": "echo",
                "data": data,
                "timestamp": datetime.utcnow().isoformat()
            })
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
