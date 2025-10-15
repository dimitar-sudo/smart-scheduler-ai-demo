from flask import Flask, render_template, request, jsonify, session
import json
import datetime
from dateutil import parser
import re
from datetime import datetime as dt
import os

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')

# List of words that should never be considered as names
excluded_names = [
    "the", "a", "an", "this", "that", "these", "those",
    "today", "tomorrow", "yesterday", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday",
    "morning", "afternoon", "evening", "night", "pm", "am",
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
    "appointment", "reservation", "booking", "schedule", "book",
    "make", "create", "add", "set", "please", "want", "need",
    "like", "would", "could", "should", "can", "will", "shall"
]

def is_time_expression(text):
    """Check if the text looks like a time expression"""
    if not text:
        return False
    
    time_patterns = [
        r'^\d{1,2}\s*(?:am|pm)$',
        r'^\d{1,2}:\d{2}\s*(?:am|pm)?$',
        r'^\d{1,2}\s*(?:o\'?clock)?\s*(?:in the\s+)?(afternoon|evening|morning|night)$',
    ]
    
    for pattern in time_patterns:
        if re.search(pattern, str(text).lower()):
            return True
    return False


def is_within_working_hours(time_str):
    """Check if the given time is within working hours (09:00-17:00)"""
    try:
        if isinstance(time_str, str):
            time_obj = parser.parse(time_str).time()
        else:
            time_obj = time_str
        
        start_time = datetime.time(9, 0)
        end_time = datetime.time(17, 0)
        return start_time <= time_obj <= end_time
    except:
        return False


def get_default_reservation():
    """Return a reservation dictionary with all required keys"""
    return {
        "title": None,
        "start": None,
        "end": None,
        "allDay": False,
        "description": 'Reservation made via chatbot'
    }


def safe_get(dictionary, key, default=None):
    """Safely get a value from dictionary with default"""
    if not isinstance(dictionary, dict):
        return default
    return dictionary.get(key, default)


def extract_name_lightweight(text):
    """Extract person name using regex patterns only"""
    # Patterns to extract names
    name_patterns = [
        r"under\s+the\s+name\s+of\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)",
        r"under\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)",
        r"for\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)(?:\s+on|\s+at|\s+tomorrow|\s+today|$)",
        r"name\s+is\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)",
        r"reservation\s+for\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)",
        r"appointment\s+for\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)",
        r"^([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)\s+(?:on|at|tomorrow|today)",
        r"(?:my|the)\s+name\s+(?:is|was)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)"
    ]
    
    for pattern in name_patterns:
        match = re.search(pattern, text)
        if match:
            name_candidate = match.group(1).strip()
            # Validate the name
            if (name_candidate.lower() not in excluded_names and
                len(name_candidate) > 1 and
                not name_candidate.isdigit() and
                not is_time_expression(name_candidate)):
                return name_candidate
    
    # Look for capitalized words that might be names (fallback)
    words = text.split()
    for i, word in enumerate(words):
        if word and word[0].isupper() and len(word) > 1:
            # Check if it's not a common word
            if word.lower() not in excluded_names and not is_time_expression(word):
                # Check if next word is also capitalized (full name)
                if i + 1 < len(words) and words[i + 1][0].isupper():
                    full_name = f"{word} {words[i + 1]}"
                    if words[i + 1].lower() not in excluded_names:
                        return full_name
                return word
    
    return None


def extract_date_lightweight(text):
    """Extract date using regex and keyword matching"""
    text_lower = text.lower()
    today = datetime.datetime.now()
    
    # Handle relative dates
    if re.search(r'\btoday\b', text_lower):
        return today.strftime("%d.%m.%Y")
    
    if re.search(r'\btomorrow\b', text_lower):
        tomorrow = today + datetime.timedelta(days=1)
        return tomorrow.strftime("%d.%m.%Y")
    
    if re.search(r'\byesterday\b', text_lower):
        yesterday = today - datetime.timedelta(days=1)
        return yesterday.strftime("%d.%m.%Y")
    
    # Handle weekday names
    weekday_map = {
        'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3,
        'friday': 4, 'saturday': 5, 'sunday': 6
    }
    
    # Check for "next [weekday]"
    next_day_match = re.search(r'next\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)', text_lower)
    if next_day_match:
        day_name = next_day_match.group(1)
        day_num = weekday_map[day_name]
        days_ahead = (day_num - today.weekday() + 7) % 7
        if days_ahead == 0:
            days_ahead = 7
        next_day = today + datetime.timedelta(days=days_ahead)
        return next_day.strftime("%d.%m.%Y")
    
    # Check for weekday without "next"
    for day_name, day_num in weekday_map.items():
        if re.search(r'\b' + day_name + r'\b', text_lower):
            days_ahead = (day_num - today.weekday() + 7) % 7
            if days_ahead == 0:
                # If it's today, return today
                return today.strftime("%d.%m.%Y")
            next_day = today + datetime.timedelta(days=days_ahead)
            return next_day.strftime("%d.%m.%Y")
    
    # Handle explicit dates (e.g., "25th December", "December 25", "25/12/2025")
    date_patterns = [
        r'(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})',  # DD/MM/YYYY or DD-MM-YYYY
        r'(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)',
        r'(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})(?:st|nd|rd|th)?'
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, text_lower)
        if match:
            try:
                # Use dateutil parser for flexible parsing
                parsed_date = parser.parse(match.group(0), fuzzy=True, dayfirst=True)
                return parsed_date.strftime("%d.%m.%Y")
            except:
                continue
    
    return None


def extract_time_lightweight(text):
    """Extract time using regex patterns"""
    text_lower = text.lower()
    
    # Enhanced time patterns
    time_patterns = [
        # 3:30 pm, 3:30pm, 15:30
        (r'(\d{1,2}):(\d{2})\s*(am|pm)', 'hm_ampm'),
        # 3 pm, 3pm
        (r'(\d{1,2})\s*(am|pm)', 'h_ampm'),
        # 3 o'clock in the afternoon
        (r'(\d{1,2})\s*(?:o\'?clock)?\s*(?:in the\s+)?(afternoon|evening|morning|night)', 'h_period'),
        # 15:30 (24-hour)
        (r'(\d{1,2}):(\d{2})(?!\s*(?:am|pm))', 'hm_24'),
    ]
    
    for pattern, pattern_type in time_patterns:
        match = re.search(pattern, text_lower)
        if match:
            try:
                if pattern_type == 'hm_ampm':
                    hour = int(match.group(1))
                    minutes = int(match.group(2))
                    period = match.group(3).lower()
                    
                    if period == 'pm' and hour < 12:
                        hour += 12
                    elif period == 'am' and hour == 12:
                        hour = 0
                    
                    return f"{hour:02d}:{minutes:02d}"
                
                elif pattern_type == 'h_ampm':
                    hour = int(match.group(1))
                    period = match.group(2).lower()
                    
                    if period == 'pm' and hour < 12:
                        hour += 12
                    elif period == 'am' and hour == 12:
                        hour = 0
                    
                    return f"{hour:02d}:00"
                
                elif pattern_type == 'h_period':
                    hour = int(match.group(1))
                    period = match.group(2).lower()
                    
                    if period in ['afternoon', 'evening', 'night']:
                        if hour < 12:
                            hour += 12
                    elif period == 'morning' and hour == 12:
                        hour = 0
                    
                    return f"{hour:02d}:00"
                
                elif pattern_type == 'hm_24':
                    hour = int(match.group(1))
                    minutes = int(match.group(2))
                    return f"{hour:02d}:{minutes:02d}"
            
            except (ValueError, IndexError):
                continue
    
    return None


def parse_reservation_text(text, current_reservation=None):
    """Process reservation text using lightweight regex-based parsing"""
    # Ensure current_reservation has all required keys
    if current_reservation is None:
        current_reservation = get_default_reservation()
    else:
        # Merge with default to ensure all keys exist
        default = get_default_reservation()
        for key in default:
            if key not in current_reservation:
                current_reservation[key] = default[key]
    
    if not text or not isinstance(text, str):
        return current_reservation
    
    # Extract name if not already present
    if not current_reservation.get("title"):
        name = extract_name_lightweight(text)
        if name:
            current_reservation["title"] = name + " Appointment"
    
    # Extract date if not already present
    if not current_reservation.get("start"):
        date_str = extract_date_lightweight(text)
        if date_str:
            current_reservation["start"] = date_str
    
    # Extract time if not already present
    if not current_reservation.get("end"):
        time_str = extract_time_lightweight(text)
        if time_str:
            current_reservation["end"] = time_str
    
    # Convert to ISO format if we have both date and time
    if current_reservation.get("start") and current_reservation.get("end"):
        try:
            # Parse the date (handles DD.MM.YYYY format)
            start_date = parser.parse(current_reservation["start"], dayfirst=True)
            
            # Parse the time (handles HH:MM format)
            time_str = current_reservation["end"]
            if ':' in time_str:
                time_parts = time_str.split(':')
                hours = int(time_parts[0])
                minutes = int(time_parts[1]) if len(time_parts) > 1 else 0
            else:
                hours = int(time_str)
                minutes = 0
            
            # Create datetime objects
            start_datetime = datetime.datetime.combine(
                start_date.date(),
                datetime.time(hours, minutes)
            )
            
            # Calculate end time (1 hour duration)
            end_datetime = start_datetime + datetime.timedelta(hours=1)
            
            # Format for FullCalendar
            current_reservation["start"] = start_datetime.strftime("%Y-%m-%dT%H:%M:%S")
            current_reservation["end"] = end_datetime.strftime("%Y-%m-%dT%H:%M:%S")
        
        except Exception as e:
            print(f"Error converting date/time: {e}")
    
    return current_reservation


def check_overlap(new_event, existing_events):
    """Check if new event overlaps with any existing events"""
    try:
        new_start = parser.parse(new_event["start"])
        new_end = parser.parse(new_event["end"])
        
        for event in existing_events:
            existing_start = parser.parse(event["start"])
            existing_end = parser.parse(event["end"])
            
            if (new_start < existing_end and new_end > existing_start):
                return True
        
        return False
    except:
        return False


@app.route('/')
def index():
    # Initialize session reservations if not exists
    if 'reservations' not in session:
        session['reservations'] = []
    return render_template('index.html')


@app.route('/process_reservation', methods=['POST'])
def process_reservation():
    try:
        user_message = request.json.get('message', '')
        current_reservation = request.json.get('current_reservation', {})
        
        # Parse the reservation
        reservation = parse_reservation_text(user_message, current_reservation)
        
        response = {
            "reservation": reservation,
            "messages": [],
            "needs_info": False,
            "success": True
        }
        
        # Check for missing information and prompt user
        title = safe_get(reservation, "title")
        start_date = safe_get(reservation, "start")
        end_time = safe_get(reservation, "end")
        
        # FIRST: Check if time is provided and validate working hours
        if end_time:
            try:
                # Extract time from the datetime string for working hours check
                time_obj = parser.parse(end_time).time()
                
                if not is_within_working_hours(time_obj):
                    response["messages"].append("The time you entered is outside working hours (09:00-17:00). Please enter a different time:")
                    response["needs_info"] = True
                    response["missing_field"] = "end"
                    reservation["end"] = None
                    return jsonify(response)
            
            except Exception as e:
                print(f"Time parsing error: {e}")
                response["messages"].append("Invalid time format. Please enter a valid time:")
                response["needs_info"] = True
                response["missing_field"] = "end"
                reservation["end"] = None
                return jsonify(response)
        
        # THEN: Check for other missing information
        if not title or title.lower() in excluded_names or is_time_expression(title):
            response["messages"].append("Please enter the name for the appointment:")
            response["needs_info"] = True
            response["missing_field"] = "title"
        
        elif not start_date:
            response["messages"].append("Please enter the date for the appointment:")
            response["needs_info"] = True
            response["missing_field"] = "start"
        
        elif not end_time:
            response["messages"].append("Please enter the time for the appointment:")
            response["needs_info"] = True
            response["missing_field"] = "end"
        
        else:
            # If all information is complete and valid, check for overlaps
            existing_reservations = session.get('reservations', [])
            
            if check_overlap(reservation, existing_reservations):
                response["messages"].append("That time is already booked. Please choose a different time.")
                response["needs_info"] = True
                response["missing_field"] = "end"
                reservation["end"] = None
            
            else:
                # Add to session and confirm
                existing_reservations.append(reservation)
                session['reservations'] = existing_reservations
                session.modified = True
                
                # Format confirmation message
                try:
                    start_dt = parser.parse(reservation["start"])
                    end_dt = parser.parse(reservation["end"])
                    response["messages"].append(
                        f"Appointment booked for {reservation['title']} on " +
                        f"{start_dt.strftime('%d.%m.%Y')} at {start_dt.strftime('%H:%M')}."
                    )
                    response["reservation_complete"] = True
                
                except Exception as e:
                    response["messages"].append(
                        f"Appointment booked for {reservation['title']}!"
                    )
                    response["reservation_complete"] = True
        
        return jsonify(response)
    
    except Exception as e:
        print(f"Error in process_reservation: {e}")
        return jsonify({
            "success": False,
            "messages": ["Sorry, there was an error processing your request. Please try again."],
            "reservation": {},
            "needs_info": False
        })


@app.route('/get_reservations', methods=['GET'])
def get_reservations():
    try:
        return jsonify(session.get('reservations', []))
    except Exception as e:
        print(f"Error in get_reservations: {e}")
        return jsonify([])


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
