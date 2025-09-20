# Improved Matchmaking App Backend - Now with PostgreSQL
# Install required packages: pip install Flask psycopg2-binary python-dotenv

from flask import Flask, request, render_template, redirect, url_for, session, flash, jsonify
import psycopg2
from psycopg2 import Error
import random
import os
from dotenv import load_dotenv
import logging
    
# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'your_super_secret_key_change_this_in_production')

# Database Configuration for PostgreSQL
db_config = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'user': os.getenv('DB_USER', 'your_pg_user'),
    'password': os.getenv('DB_PASSWORD', 'your_pg_password'),
    'database': os.getenv('DB_NAME', 'your_pg_db'),
    'port': os.getenv('DB_PORT', '5432')
}

def get_db_connection():
    """Establishes a connection to the PostgreSQL database with better error handling."""
    try:
        conn = psycopg2.connect(**db_config)
        return conn
    except Error as err:
        logger.error(f"Database connection error: {err}")
        return None

def create_tables_if_not_exist():
    """Create tables if they don't exist."""
    conn = get_db_connection()
    if conn is None:
        return False
    
    try:
        cursor = conn.cursor()
        
        # Create users table with PostgreSQL-compatible syntax
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            age INT NOT NULL,
            gender VARCHAR(50) NOT NULL,
            interested_in VARCHAR(50) NOT NULL,
            preference VARCHAR(50) NOT NULL,
            hobbies VARCHAR(50) NOT NULL,
            assigned_match_id INT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
        cursor.execute(create_table_sql)

        # Create the trigger function and trigger for updated_at column
        # This emulates MySQL's ON UPDATE CURRENT_TIMESTAMP
        trigger_func_sql = """
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ language 'plpgsql';
        """
        cursor.execute(trigger_func_sql)

        trigger_sql = """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'set_users_updated_at') THEN
                CREATE TRIGGER set_users_updated_at
                BEFORE UPDATE ON users
                FOR EACH ROW
                EXECUTE PROCEDURE update_updated_at_column();
            END IF;
        END $$;
        """
        cursor.execute(trigger_sql)

        # Create indexes
        create_indexes_sql = """
        CREATE INDEX IF NOT EXISTS idx_gender_interested ON users (gender, interested_in);
        CREATE INDEX IF NOT EXISTS idx_assigned_match ON users (assigned_match_id);
        CREATE INDEX IF NOT EXISTS idx_hobbies ON users (hobbies);
        CREATE INDEX IF NOT EXISTS idx_age ON users (age);
        """
        cursor.execute(create_indexes_sql)
        
        conn.commit()
        logger.info("Database tables and triggers created successfully")
        return True
        
    except Error as err:
        logger.error(f"Error creating tables: {err}")
        return False
    finally:
        cursor.close()
        conn.close()

@app.route('/')
def index():
    """Renders the landing page."""
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Handles user registration with improved validation."""
    if request.method == 'POST':
        # Get form data with validation
        name = request.form.get('name', '').strip()
        age_str = request.form.get('age', '')
        gender = request.form.get('gender', '')
        interested_in = request.form.get('interested_in', '')
        preference = request.form.get('preference', '')
        hobbies = request.form.get('hobbies', '')

        # Basic validation
        if not all([name, age_str, gender, interested_in, preference, hobbies]):
            flash('All fields are required!', 'error')
            return render_template('register.html')

        try:
            age = int(age_str)
            if age < 18 or age > 100:
                flash('Age must be between 18 and 100!', 'error')
                return render_template('register.html')
        except ValueError:
            flash('Please enter a valid age!', 'error')
            return render_template('register.html')

        # Check if user already exists (optional - based on your business logic)
        conn = get_db_connection()
        if conn is None:
            flash('Database connection failed. Please try again.', 'error')
            return render_template('register.html')
        
        try:
            cursor = conn.cursor()
            
            # Insert the new user
            sql = """INSERT INTO users (name, age, gender, interested_in, preference, hobbies) 
                     VALUES (%s, %s, %s, %s, %s, %s) RETURNING id"""
            cursor.execute(sql, (name, age, gender, interested_in, preference, hobbies))
            # Fetch the new user's ID
            new_user_id = cursor.fetchone()[0]
            conn.commit()
            
            # Store user info in session
            session['user_id'] = new_user_id
            session['user_name'] = name
            
            logger.info(f"User {name} (ID: {new_user_id}) registered successfully")
            return redirect(url_for('loading'))
            
        except Error as err:
            logger.error(f"Registration error: {err}")
            conn.rollback()
            flash('Registration failed. Please try again.', 'error')
            return render_template('register.html')
        finally:
            cursor.close()
            conn.close()
            
    return render_template('register.html')

@app.route('/loading')
def loading():
    """Displays loading page with two-phase process: data collection then matching."""
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('index'))

    return render_template('loading.html')

@app.route('/process_match')
def process_match():
    """Two-phase AJAX endpoint: 20 seconds data collection + matching process."""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'message': 'User not found'})

    logger.info(f"Starting two-phase matching process for user {user_id}")
    
    # Phase 1: Data Collection (20 seconds)
    logger.info("Phase 1: Starting data collection from user profiles...")
    logger.info("Phase 1: Data collection completed")
    
    # Phase 2: Matching Process (10 seconds)
    logger.info("Phase 2: Starting matchmaking algorithm...")
    
    match_found = find_match_for_user(user_id)
    
    logger.info("Phase 2: Matchmaking process completed")
    
    return jsonify({
        'success': True, 
        'match_found': match_found,
        'redirect_url': url_for('matches')
    })

def calculate_match_score(user_data, potential_match):
    """Calculate compatibility score between users."""
    score = 0
    user_age, user_preference, user_hobbies = user_data
    match_age, match_hobbies = potential_match[1], potential_match[2]
    
    # Age compatibility
    age_diff = abs(user_age - match_age)
    if user_preference == 'same_age' and age_diff <= 2:
        score += 30
    elif user_preference == 'different_age' and age_diff > 3:
        score += 30
    elif user_preference == 'no_preference':
        score += 15
    
    # Hobby compatibility
    if user_preference == 'hobbies' and user_hobbies == match_hobbies:
        score += 40
    elif user_hobbies == match_hobbies:
        score += 20
    
    # Age proximity bonus (closer ages get slight bonus unless different_age preference)
    if user_preference != 'different_age':
        if age_diff <= 1:
            score += 10
        elif age_diff <= 3:
            score += 5
    
    return score

def find_match_for_user(user_id):
    """Improved matchmaking algorithm with scoring system."""
    conn = get_db_connection()
    if conn is None:
        return False
    
    try:
        cursor = conn.cursor()
        
        # PostgreSQL handles transaction logic slightly differently, but the concepts are similar.
        # We start a transaction to ensure atomicity.
        # This is the default for psycopg2, but explicit control is good practice.
        
        # Get current user data
        user_sql = "SELECT age, preference, hobbies, gender, interested_in FROM users WHERE id = %s"
        cursor.execute(user_sql, (user_id,))
        user_result = cursor.fetchone()
        
        if not user_result:
            return False
            
        user_age, user_preference, user_hobbies, user_gender, user_interested_in = user_result
        
        # Find potential matches with locking
        # PostgreSQL's "FOR UPDATE" works similarly to MySQL's
        match_sql = """
            SELECT id, age, hobbies, gender, preference
            FROM users 
            WHERE interested_in = %s
              AND gender = %s
              AND id != %s 
              AND assigned_match_id IS NULL
            FOR UPDATE
        """
        cursor.execute(match_sql, (user_gender, user_interested_in, user_id))
        potential_matches = cursor.fetchall()
        
        if not potential_matches:
            # No match found, update user's assigned_match_id to NULL
            update_sql = "UPDATE users SET assigned_match_id = NULL WHERE id = %s"
            cursor.execute(update_sql, (user_id,))
            conn.commit()
            return False
        
        # Calculate scores for all potential matches
        scored_matches = []
        for match in potential_matches:
            score = calculate_match_score((user_age, user_preference, user_hobbies), match)
            scored_matches.append((match[0], score))  # (match_id, score)
        
        # Sort by score (highest first)
        scored_matches.sort(key=lambda x: x[1], reverse=True)
        
        # Get the best match (or random from top 3 if multiple high scores)
        top_matches = [m for m in scored_matches if m[1] == scored_matches[0][1]]
        selected_match_id = random.choice(top_matches)[0]
        
        # Create two-way match
        update_user_sql = "UPDATE users SET assigned_match_id = %s WHERE id = %s"
        cursor.execute(update_user_sql, (selected_match_id, user_id))
        
        update_match_sql = "UPDATE users SET assigned_match_id = %s WHERE id = %s"
        cursor.execute(update_match_sql, (user_id, selected_match_id))
        
        conn.commit()
        logger.info(f"Match created between users {user_id} and {selected_match_id}")
        return True
        
    except Error as err:
        logger.error(f"Matchmaking error: {err}")
        conn.rollback()
        return False
    finally:
        cursor.close()
        conn.close()

@app.route('/matches')
def matches():
    """Display the assigned match with enhanced information."""
    user_id = session.get('user_id')
    if not user_id:
        flash('Please register first!', 'error')
        return redirect(url_for('index'))

    conn = get_db_connection()
    if conn is None:
        flash('Database connection failed.', 'error')
        return redirect(url_for('index'))

    try:
        # PostgreSQL's DictCursor can be used for dictionary-like results
        cursor = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        # Get user's assigned match
        user_sql = "SELECT assigned_match_id, name FROM users WHERE id = %s"
        cursor.execute(user_sql, (user_id,))
        user_result = cursor.fetchone()
        
        assigned_match = None
        if user_result and user_result['assigned_match_id']:
            match_id = user_result['assigned_match_id']
            
            # Get match details
            match_sql = """
                SELECT name, age, gender, hobbies, preference, created_at
                FROM users WHERE id = %s
            """
            cursor.execute(match_sql, (match_id,))
            assigned_match = cursor.fetchone()

        return render_template('matches.html', 
                             match=assigned_match, 
                             user_name=user_result['name'] if user_result else None)
        
    except Error as err:
        logger.error(f"Matches query error: {err}")
        flash('Error loading matches.', 'error')
        return redirect(url_for('index'))
    finally:
        cursor.close()
        conn.close()

@app.route('/debug_users')
def debug_users():
    """Debug route to view all users and their preferences (for testing only)."""
    if not app.debug:
        return "Debug mode only", 403
    
    conn = get_db_connection()
    if conn is None:
        return "Database connection failed", 500
    
    try:
        cursor = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        cursor.execute("""
            SELECT id, name, age, gender, interested_in, hobbies, preference, assigned_match_id, created_at
            FROM users 
            ORDER BY created_at DESC
        """)
        users = cursor.fetchall()
        
        # Get match details
        for user in users:
            if user['assigned_match_id']:
                cursor.execute("""
                    SELECT name, gender, age, hobbies 
                    FROM users 
                    WHERE id = %s
                """, (user['assigned_match_id'],))
                match_info = cursor.fetchone()
                user['match_info'] = match_info
            else:
                user['match_info'] = None
        
        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Debug - User Data</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 20px; }
                table { border-collapse: collapse; width: 100%; }
                th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
                th { background-color: #f2f2f2; }
                .male { background-color: #e3f2fd; }
                .female { background-color: #fce4ec; }
                .no-match { background-color: #ffebee; }
            </style>
        </head>
        <body>
            <h1>Debug: All Users and Matches</h1>
            <a href="/reset_all_matches" onclick="return confirm('Reset all matches?')">Reset All Matches</a> | 
            <a href="/">Back to Home</a>
            <table>
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Name</th>
                        <th>Age</th>
                        <th>Gender</th>
                        <th>Interested In</th>
                        <th>Hobbies</th>
                        <th>Preference</th>
                        <th>Match Status</th>
                        <th>Matched With</th>
                    </tr>
                </thead>
                <tbody>
        """
        
        for user in users:
            row_class = user['gender'] if user['gender'] in ['male', 'female'] else ''
            if not user['match_info']:
                row_class += ' no-match'
            
            match_info = ""
            if user['match_info']:
                match_info = f"{user['match_info']['name']} ({user['match_info']['gender']}, {user['match_info']['age']}, {user['match_info']['hobbies']})"
            else:
                match_info = "No match"
            
            html += f"""
                    <tr class="{row_class}">
                        <td>{user['id']}</td>
                        <td>{user['name']}</td>
                        <td>{user['age']}</td>
                        <td>{user['gender']}</td>
                        <td>{user['interested_in']}</td>
                        <td>{user['hobbies']}</td>
                        <td>{user['preference']}</td>
                        <td>{'Matched' if user['assigned_match_id'] else 'No Match'}</td>
                        <td>{match_info}</td>
                    </tr>
            """
        
        html += """
                </tbody>
            </table>
        </body>
        </html>
        """
        
        return html
        
    except Error as err:
        logger.error(f"Debug query error: {err}")
        return f"Error: {err}", 500
    finally:
        cursor.close()
        conn.close()

@app.route('/reset_all_matches')
def reset_all_matches():
    """Reset all matches (for testing only)."""
    if not app.debug:
        return "Debug mode only", 403
    
    conn = get_db_connection()
    if conn is None:
        return "Database connection failed", 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET assigned_match_id = NULL")
        conn.commit()
        logger.info("All matches reset")
        return redirect(url_for('debug_users'))
    except Error as err:
        logger.error(f"Reset error: {err}")
        return f"Error: {err}", 500
    finally:
        cursor.close()
        conn.close()

@app.route('/reset')
def reset():
    """Reset user session (for testing purposes)."""
    session.clear()
    return redirect(url_for('index'))

@app.errorhandler(404)
def not_found_error(error):
    return render_template('error.html', 
                         error_code=404, 
                         error_message="Page not found"), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template('error.html', 
                         error_code=500, 
                         error_message="Internal server error"), 500

if __name__ == '__main__':
    # Create tables on startup
    create_tables_if_not_exist()
    
    # Run the app
    app.run(debug=True, host='0.0.0.0', port=5000)