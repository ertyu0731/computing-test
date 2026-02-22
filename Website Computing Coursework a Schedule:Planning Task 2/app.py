from flask import Flask, render_template, request, jsonify, redirect, url_for
from database import init_db, get_db
from datetime import datetime, timedelta
import json

app = Flask(__name__)
app.secret_key = 'stride-secret-key-2026'

# Initialize database on startup
with app.app_context():
    init_db()

# ============ HELPER FUNCTIONS ============

def get_week_dates():
    """Get Monday-Sunday dates for the current week"""
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday())
    return [monday + timedelta(days=i) for i in range(7)]

def distribute_tasks_to_week(tasks, study_times):
    """Distribute tasks across the week based on due dates, priority, and available study time"""
    week_dates = get_week_dates()
    day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    
    # Build study hours lookup
    study_hours_map = {}
    for st in study_times:
        study_hours_map[st['study_date']] = st['hours']
    
    # Build weekly schedule
    weekly = []
    for i, date in enumerate(week_dates):
        date_str = date.strftime('%Y-%m-%d')
        hours = study_hours_map.get(date_str, 0)
        
        # Get tasks due on or before this date that aren't completed
        day_tasks = [t for t in tasks if t['due_date'] and t['due_date'] >= date_str and t['status'] != 'Completed']
        
        weekly.append({
            'day': day_names[i],
            'date': date_str,
            'date_display': date.strftime('%d %b'),
            'hours': hours,
            'tasks': day_tasks[:3],  # max 3 tasks per day view
            'is_today': date == datetime.now().date()
        })
    
    return weekly

# ============ ROUTES ============

@app.route('/')
def index():
    """Home page - weekly schedule view with daily tasks"""
    db = get_db()
    
    # Get all incomplete tasks
    tasks = db.execute('''
        SELECT * FROM tasks 
        WHERE status != 'Completed' OR completed_at IS NULL
        ORDER BY 
            due_date,
            CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END
    ''').fetchall()
    
    # Get study times
    study_times = db.execute('SELECT * FROM study_times ORDER BY study_date').fetchall()
    
    # Get today's tasks
    today_str = datetime.now().strftime('%Y-%m-%d')
    today_tasks = db.execute('''
        SELECT * FROM tasks 
        WHERE date(due_date) = ? AND (status != 'Completed' OR completed_at IS NULL)
        ORDER BY 
            CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END
    ''', [today_str]).fetchall()
    
    # Build weekly schedule
    weekly = distribute_tasks_to_week([dict(t) for t in tasks], [dict(s) for s in study_times])
    
    return render_template('index.html', 
                         tasks=today_tasks, 
                         weekly=weekly,
                         today=today_str,
                         active_page='home')

@app.route('/tasks')
def tasks():
    """Tasks page - table of all active tasks"""
    db = get_db()
    all_tasks = db.execute('''
        SELECT * FROM tasks 
        WHERE status != 'Completed' OR completed_at IS NULL
        ORDER BY 
            CASE status WHEN 'Not Started' THEN 1 WHEN 'In Progress' THEN 2 ELSE 3 END,
            CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
            due_date
    ''').fetchall()
    return render_template('tasks.html', tasks=all_tasks, active_page='tasks')

@app.route('/schedule')
def schedule():
    """Schedule page - auto-generated editable schedule"""
    db = get_db()
    
    # Get incomplete tasks sorted by due date and priority
    tasks = db.execute('''
        SELECT * FROM tasks 
        WHERE status != 'Completed' OR completed_at IS NULL
        ORDER BY 
            due_date,
            CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END
    ''').fetchall()
    
    # Get study times
    study_times = db.execute('SELECT * FROM study_times ORDER BY study_date').fetchall()
    
    return render_template('schedule.html', tasks=tasks, study_times=study_times, active_page='schedule')

@app.route('/archive')
def archive():
    """Archive page - completed tasks"""
    db = get_db()
    completed_tasks = db.execute('''
        SELECT * FROM tasks 
        WHERE status = 'Completed' AND completed_at IS NOT NULL
        ORDER BY completed_at DESC
    ''').fetchall()
    return render_template('archive.html', tasks=completed_tasks, active_page='archive')

@app.route('/settings')
def settings():
    """Settings page - study time configuration"""
    db = get_db()
    study_times = db.execute('SELECT * FROM study_times ORDER BY study_date').fetchall()
    return render_template('settings.html', study_times=study_times, active_page='settings')

@app.route('/onboarding')
def onboarding():
    """Onboarding slideshow"""
    return render_template('onboarding.html')

# ============ API ROUTES ============

@app.route('/api/tasks', methods=['POST'])
def create_task():
    """Create a new task"""
    data = request.json
    db = get_db()
    db.execute('''
        INSERT INTO tasks (title, subject, status, due_date, priority, time_needed)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', [
        data.get('title'),
        data.get('subject'),
        data.get('status', 'Not Started'),
        data.get('due_date'),
        data.get('priority', 'Medium'),
        data.get('time_needed', 1)
    ])
    db.commit()
    return jsonify({'success': True})

@app.route('/api/tasks/<int:task_id>', methods=['PUT'])
def update_task(task_id):
    """Update an existing task"""
    data = request.json
    db = get_db()
    db.execute('''
        UPDATE tasks 
        SET title = ?, subject = ?, status = ?, due_date = ?, priority = ?, time_needed = ?
        WHERE id = ?
    ''', [
        data.get('title'),
        data.get('subject'),
        data.get('status'),
        data.get('due_date'),
        data.get('priority'),
        data.get('time_needed'),
        task_id
    ])
    db.commit()
    return jsonify({'success': True})

@app.route('/api/tasks/<int:task_id>/complete', methods=['POST'])
def complete_task(task_id):
    """Mark a task as completed"""
    db = get_db()
    db.execute('''
        UPDATE tasks 
        SET status = 'Completed', completed_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', [task_id])
    db.commit()
    return jsonify({'success': True})

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
def delete_task(task_id):
    """Delete a task"""
    db = get_db()
    db.execute('DELETE FROM tasks WHERE id = ?', [task_id])
    db.commit()
    return jsonify({'success': True})

# Study times API
@app.route('/api/study-times', methods=['GET'])
def get_study_times():
    """Get all study times"""
    db = get_db()
    times = db.execute('SELECT * FROM study_times ORDER BY study_date').fetchall()
    return jsonify([dict(t) for t in times])

@app.route('/api/study-times', methods=['POST'])
def save_study_times():
    """Save study time entries (replaces all)"""
    data = request.json
    db = get_db()
    
    # Clear existing entries
    db.execute('DELETE FROM study_times')
    
    # Insert new entries
    for entry in data.get('entries', []):
        if entry.get('study_date') and entry.get('hours'):
            db.execute('''
                INSERT INTO study_times (study_date, hours)
                VALUES (?, ?)
            ''', [entry['study_date'], float(entry['hours'])])
    
    db.commit()
    return jsonify({'success': True})

@app.route('/api/settings', methods=['POST'])
def update_settings():
    """Update settings"""
    data = request.json
    db = get_db()
    db.execute('''
        UPDATE settings 
        SET study_start_time = ?, study_end_time = ?, excluded_days = ?
        WHERE id = 1
    ''', [
        data.get('study_start_time'),
        data.get('study_end_time'),
        data.get('excluded_days', '')
    ])
    db.commit()
    return jsonify({'success': True})

if __name__ == '__main__':
    app.run(debug=True, port=5001)
