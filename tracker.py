from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.options import Options
import pickle
import json
import time
from datetime import datetime
from Spammer import Wspammer, LocalStorage

class WhatsAppTracker(Wspammer):
    def __init__(self, headless=False):
        chrome_options = Options()
        if headless:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        
        self.driver = webdriver.Chrome(options=chrome_options)
        self.driver.get('https://web.whatsapp.com')
        self.storage = LocalStorage(self.driver)
        self.tracked_contacts = []
        self.message_callbacks = []
        self.status_callbacks = []
        
    def add_message_callback(self, callback):
        """Add a callback function to be called when new messages are detected"""
        self.message_callbacks.append(callback)
        
    def add_status_callback(self, callback):
        """Add a callback function to be called when status changes are detected"""
        self.status_callbacks.append(callback)
        
    def track_contact(self, contact_name):
        """Add a contact to the tracking list"""
        if contact_name not in self.tracked_contacts:
            self.tracked_contacts.append(contact_name)
            return True
        return False
        
    def untrack_contact(self, contact_name):
        """Remove a contact from the tracking list"""
        if contact_name in self.tracked_contacts:
            self.tracked_contacts.remove(contact_name)
            return True
        return False
        
    def get_tracked_contacts(self):
        """Get list of tracked contacts"""
        return self.tracked_contacts
        
    def get_recent_messages(self, contact_name, limit=50):
        """Get recent messages from a specific contact"""
        try:
            wait = WebDriverWait(self.driver, 10)
            
            # Search for contact
            searchbox = wait.until(EC.presence_of_element_located(
                (By.XPATH, '//*[@id="side"]/div[2]/div/label/input')))
            searchbox.clear()
            searchbox.send_keys(contact_name)
            time.sleep(2)
            
            # Click on contact
            searchbox.send_keys(Keys.ENTER)
            time.sleep(2)
            
            # Get messages
            messages = []
            message_elements = self.driver.find_elements(By.CLASS_NAME, "message-in") + \
                             self.driver.find_elements(By.CLASS_NAME, "message-out")
            
            for msg_elem in message_elements[-limit:]:
                try:
                    text_elem = msg_elem.find_element(By.CLASS_NAME, "copyable-text")
                    message_text = text_elem.text
                    
                    # Determine if sent or received
                    msg_type = "received" if "message-in" in msg_elem.get_attribute("class") else "sent"
                    
                    messages.append({
                        "text": message_text,
                        "type": msg_type,
                        "timestamp": datetime.utcnow().isoformat()
                    })
                except NoSuchElementException:
                    continue
                    
            return messages
        except Exception as e:
            print(f"Error getting messages: {e}")
            return []
            
    def monitor_messages(self, interval=5):
        """Monitor messages in real-time (blocking function)"""
        last_message_count = {}
        
        while True:
            try:
                for contact in self.tracked_contacts:
                    messages = self.get_recent_messages(contact, limit=10)
                    
                    if contact not in last_message_count:
                        last_message_count[contact] = len(messages)
                    else:
                        if len(messages) > last_message_count[contact]:
                            # New messages detected
                            new_messages = messages[last_message_count[contact]:]
                            for callback in self.message_callbacks:
                                callback(contact, new_messages)
                            last_message_count[contact] = len(messages)
                            
                time.sleep(interval)
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Error in monitoring: {e}")
                time.sleep(interval)
                
    def get_contact_status(self, contact_name):
        """Get online/offline status of a contact"""
        try:
            wait = WebDriverWait(self.driver, 10)
            
            # Search for contact
            searchbox = wait.until(EC.presence_of_element_located(
                (By.XPATH, '//*[@id="side"]/div[2]/div/label/input')))
            searchbox.clear()
            searchbox.send_keys(contact_name)
            time.sleep(2)
            
            # Click on contact
            searchbox.send_keys(Keys.ENTER)
            time.sleep(2)
            
            # Try to get status
            try:
                status_elem = self.driver.find_element(By.XPATH, 
                    '//*[@id="main"]/header/div[2]/div[2]/span')
                status_text = status_elem.text
                
                return {
                    "contact": contact_name,
                    "status": status_text,
                    "timestamp": datetime.utcnow().isoformat()
                }
            except NoSuchElementException:
                return {
                    "contact": contact_name,
                    "status": "unknown",
                    "timestamp": datetime.utcnow().isoformat()
                }
        except Exception as e:
            print(f"Error getting status: {e}")
            return None
            
    def get_all_chats(self):
        """Get list of all active chats"""
        try:
            wait = WebDriverWait(self.driver, 10)
            
            # Wait for chat list to load
            wait.until(EC.presence_of_element_located(
                (By.XPATH, '//*[@id="pane-side"]')))
            
            # Get all chat elements
            chat_elements = self.driver.find_elements(By.CSS_SELECTOR, 
                'div[role="listitem"]')
            
            chats = []
            for chat_elem in chat_elements:
                try:
                    # Get contact name
                    name_elem = chat_elem.find_element(By.CSS_SELECTOR, 
                        'span[dir="auto"][title]')
                    contact_name = name_elem.get_attribute('title')
                    
                    # Get last message preview
                    try:
                        last_msg_elem = chat_elem.find_element(By.CSS_SELECTOR, 
                            'span.selectable-text')
                        last_message = last_msg_elem.text
                    except NoSuchElementException:
                        last_message = ""
                    
                    chats.append({
                        "name": contact_name,
                        "last_message": last_message
                    })
                except NoSuchElementException:
                    continue
                    
            return chats
        except Exception as e:
            print(f"Error getting chats: {e}")
            return []
            
    def export_chat_history(self, contact_name):
        """Export complete chat history with a contact"""
        messages = self.get_recent_messages(contact_name, limit=1000)
        return {
            "contact": contact_name,
            "message_count": len(messages),
            "messages": messages,
            "exported_at": datetime.utcnow().isoformat()
        }
