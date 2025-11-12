// Global state
let ws = null;
let currentContact = null;
let trackedContacts = [];

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    initWebSocket();
    loadStats();
    setupEventListeners();
});

// WebSocket connection
function initWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws`;
    
    ws = new WebSocket(wsUrl);
    
    ws.onopen = () => {
        updateConnectionStatus(true);
        showToast('Connected to server', 'success');
    };
    
    ws.onclose = () => {
        updateConnectionStatus(false);
        showToast('Disconnected from server', 'error');
        // Reconnect after 5 seconds
        setTimeout(initWebSocket, 5000);
    };
    
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleWebSocketMessage(data);
    };
    
    ws.onerror = (error) => {
        console.error('WebSocket error:', error);
    };
}

function handleWebSocketMessage(data) {
    switch(data.type) {
        case 'contact_tracked':
            showToast(`Now tracking ${data.contact}`, 'success');
            loadStats();
            break;
        case 'new_message':
            showToast(`New message from ${data.contact}`, 'info');
            if (currentContact === data.contact) {
                loadMessages();
            }
            break;
        case 'status_change':
            showToast(`${data.contact} is ${data.status}`, 'info');
            break;
    }
}

function updateConnectionStatus(connected) {
    const statusDot = document.getElementById('connectionStatus');
    const statusText = document.getElementById('statusText');
    
    if (connected) {
        statusDot.classList.add('connected');
        statusText.textContent = 'Connected';
    } else {
        statusDot.classList.remove('connected');
        statusText.textContent = 'Disconnected';
    }
}

// Session Management
async function loginSession() {
    try {
        showToast('Initializing session...', 'info');
        const response = await fetch('/api/session/login', {
            method: 'POST'
        });
        const data = await response.json();
        
        if (response.ok) {
            showToast(data.message, 'success');
        } else {
            showToast('Failed to initialize session', 'error');
        }
    } catch (error) {
        showToast('Error: ' + error.message, 'error');
    }
}

async function checkSession() {
    try {
        const response = await fetch('/api/session/check', {
            method: 'POST'
        });
        const data = await response.json();
        
        if (data.logged_in) {
            showToast('Session is active', 'success');
            loadStats();
        } else {
            showToast('Not logged in', 'error');
        }
    } catch (error) {
        showToast('Error: ' + error.message, 'error');
    }
}

async function saveSession() {
    const sessionName = document.getElementById('sessionName').value;
    if (!sessionName) {
        showToast('Please enter a session name', 'error');
        return;
    }
    
    try {
        const response = await fetch(`/api/session/save?session_name=${sessionName}`, {
            method: 'POST'
        });
        const data = await response.json();
        
        if (response.ok) {
            showToast(data.message, 'success');
            document.getElementById('sessionName').value = '';
        } else {
            showToast('Failed to save session', 'error');
        }
    } catch (error) {
        showToast('Error: ' + error.message, 'error');
    }
}

async function loadSession() {
    const sessionName = document.getElementById('sessionName').value;
    if (!sessionName) {
        showToast('Please enter a session name', 'error');
        return;
    }
    
    try {
        const response = await fetch(`/api/session/load?session_name=${sessionName}`, {
            method: 'POST'
        });
        const data = await response.json();
        
        if (response.ok) {
            showToast(data.message, 'success');
            document.getElementById('sessionName').value = '';
            loadStats();
        } else {
            showToast('Failed to load session', 'error');
        }
    } catch (error) {
        showToast('Error: ' + error.message, 'error');
    }
}

// Statistics
async function loadStats() {
    try {
        const response = await fetch('/api/stats');
        const data = await response.json();
        
        document.getElementById('totalContacts').textContent = data.total_contacts;
        document.getElementById('trackedContacts').textContent = data.tracked_contacts;
        document.getElementById('totalMessages').textContent = data.total_messages;
        
        loadTrackedContacts();
    } catch (error) {
        console.error('Error loading stats:', error);
    }
}

async function loadTrackedContacts() {
    try {
        const response = await fetch('/api/contacts');
        const data = await response.json();
        
        const tracked = data.contacts.filter(c => c.is_tracked);
        trackedContacts = tracked;
        
        const listElement = document.getElementById('trackedContactsList');
        
        if (tracked.length === 0) {
            listElement.innerHTML = '<p class="empty-state">No contacts tracked yet</p>';
            return;
        }
        
        listElement.innerHTML = tracked.map(contact => `
            <div class="contact-item">
                <span class="contact-name">${contact.name}</span>
                <div class="contact-actions">
                    <button class="btn btn-small" onclick="viewContact('${contact.name}')">View</button>
                    <button class="btn btn-small btn-danger" onclick="untrackContact('${contact.name}')">Untrack</button>
                </div>
            </div>
        `).join('');
    } catch (error) {
        console.error('Error loading tracked contacts:', error);
    }
}

// Chats
async function loadAllChats() {
    try {
        showToast('Loading chats...', 'info');
        const response = await fetch('/api/contacts/chats');
        const data = await response.json();
        
        const listElement = document.getElementById('chatsList');
        
        if (data.chats.length === 0) {
            listElement.innerHTML = '<p class="empty-state">No chats found</p>';
            return;
        }
        
        listElement.innerHTML = data.chats.map(chat => `
            <div class="chat-item">
                <div class="chat-info">
                    <div class="chat-name">${chat.name}</div>
                    <div class="chat-preview">${chat.last_message || 'No messages'}</div>
                </div>
                <div class="chat-actions">
                    <button class="btn btn-small btn-primary" onclick="trackContact('${chat.name}')">Track</button>
                    <button class="btn btn-small" onclick="viewContact('${chat.name}')">View</button>
                </div>
            </div>
        `).join('');
        
        showToast(`Loaded ${data.chats.length} chats`, 'success');
    } catch (error) {
        showToast('Error loading chats: ' + error.message, 'error');
    }
}

async function trackContact(contactName) {
    try {
        const response = await fetch(`/api/contacts/track?contact_name=${encodeURIComponent(contactName)}`, {
            method: 'POST'
        });
        const data = await response.json();
        
        if (response.ok) {
            showToast(data.message, 'success');
            loadStats();
        } else {
            showToast('Failed to track contact', 'error');
        }
    } catch (error) {
        showToast('Error: ' + error.message, 'error');
    }
}

async function untrackContact(contactName) {
    try {
        const response = await fetch(`/api/contacts/untrack?contact_name=${encodeURIComponent(contactName)}`, {
            method: 'POST'
        });
        const data = await response.json();
        
        if (response.ok) {
            showToast(data.message, 'success');
            loadStats();
        } else {
            showToast('Failed to untrack contact', 'error');
        }
    } catch (error) {
        showToast('Error: ' + error.message, 'error');
    }
}

function viewContact(contactName) {
    currentContact = contactName;
    document.getElementById('contactNameInput').value = contactName;
    switchTab('messages');
    loadMessages();
}

// Messages
async function loadMessages() {
    const contactName = document.getElementById('contactNameInput').value;
    if (!contactName) {
        showToast('Please enter a contact name', 'error');
        return;
    }
    
    currentContact = contactName;
    
    try {
        showToast('Loading messages...', 'info');
        const response = await fetch(`/api/messages/${encodeURIComponent(contactName)}`);
        const data = await response.json();
        
        const listElement = document.getElementById('messagesList');
        
        if (data.messages.length === 0) {
            listElement.innerHTML = '<p class="empty-state">No messages found</p>';
            return;
        }
        
        listElement.innerHTML = data.messages.map(msg => `
            <div class="message-item ${msg.type}">
                <div class="message-text">${escapeHtml(msg.text)}</div>
                <div class="message-time">${formatTime(msg.timestamp)}</div>
            </div>
        `).join('');
        
        // Scroll to bottom
        listElement.scrollTop = listElement.scrollHeight;
        
        showToast(`Loaded ${data.messages.length} messages`, 'success');
    } catch (error) {
        showToast('Error loading messages: ' + error.message, 'error');
    }
}

async function exportChat() {
    const contactName = document.getElementById('contactNameInput').value;
    if (!contactName) {
        showToast('Please enter a contact name', 'error');
        return;
    }
    
    try {
        showToast('Exporting chat...', 'info');
        const response = await fetch(`/api/export/${encodeURIComponent(contactName)}`);
        const data = await response.json();
        
        // Download as JSON
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${contactName}_chat_export.json`;
        a.click();
        URL.revokeObjectURL(url);
        
        showToast('Chat exported successfully', 'success');
    } catch (error) {
        showToast('Error exporting chat: ' + error.message, 'error');
    }
}

// Activity
async function refreshActivity() {
    showToast('Activity refresh not yet implemented', 'info');
}

// Tab switching
function switchTab(tabName) {
    // Remove active class from all tabs and content
    document.querySelectorAll('.tab').forEach(tab => tab.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
    
    // Add active class to selected tab and content
    const tabs = document.querySelectorAll('.tab');
    if (tabName === 'chats') {
        tabs[0].classList.add('active');
        document.getElementById('chatsTab').classList.add('active');
    } else if (tabName === 'messages') {
        tabs[1].classList.add('active');
        document.getElementById('messagesTab').classList.add('active');
    } else if (tabName === 'activity') {
        tabs[2].classList.add('active');
        document.getElementById('activityTab').classList.add('active');
    }
}

// Event listeners
function setupEventListeners() {
    // Search functionality
    const chatSearch = document.getElementById('chatSearch');
    chatSearch.addEventListener('input', (e) => {
        const searchTerm = e.target.value.toLowerCase();
        const chatItems = document.querySelectorAll('.chat-item');
        
        chatItems.forEach(item => {
            const name = item.querySelector('.chat-name').textContent.toLowerCase();
            if (name.includes(searchTerm)) {
                item.style.display = 'flex';
            } else {
                item.style.display = 'none';
            }
        });
    });
    
    // Enter key for loading messages
    const contactInput = document.getElementById('contactNameInput');
    contactInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            loadMessages();
        }
    });
}

// Utility functions
function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.animation = 'slideIn 0.3s ease reverse';
        setTimeout(() => {
            container.removeChild(toast);
        }, 300);
    }, 3000);
}

function formatTime(timestamp) {
    const date = new Date(timestamp);
    return date.toLocaleString();
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
