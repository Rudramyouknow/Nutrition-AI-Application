from flask import send_file
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.platypus import Table, TableStyle
import pandas as pd
import re
import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify
from groq import Groq
from flask import Flask, render_template, request, jsonify, redirect, session
import sqlite3

app = Flask(__name__)
app.secret_key = "secret123"

#app = Flask(__name__)

# --- CONFIGURATION ---
os.environ['GROQ_API_KEY'] = "XYZ"

# --- NUTRIENT THRESHOLDS ---
RDA= {
    'protein_g': 70.0,
    'carbs_g': 250.0,
    'fat_g': 30.0,
    'iron_mg': 18.0,
    'calcium_mg': 500.0,
    'vitamin_a_iu': 600.0,
    'vitamin_c_mg': 70.0
}

def load_and_clean_data():
    file_path = os.path.join(os.getcwd(), 'nutrition_90_days.csv')
    if not os.path.exists(file_path):
        return None
    try:
        df = pd.read_csv(file_path)
        df.columns = df.columns.str.strip()
        df['date'] = pd.to_datetime(df['date'], dayfirst=True, errors='coerce')
        return df.dropna(subset=['date'])
    except Exception as e:
        return None

df_global = load_and_clean_data()

NUTRIENT_MAP = {
    'protein': ('protein_g', 'g'),
    'carb': ('carbs_g', 'g'),
    'fat': ('fat_g', 'g'),
    'calorie': ('calories', 'kcal'),
    'iron': ('iron_mg', 'mg'),
    'calcium': ('calcium_mg', 'mg'),
    'vitamin a': ('vitamin_a_iu', 'IU'),
    'vitamin c': ('vitamin_c_mg', 'mg'),
}

def extract_date(query):
    date_match = re.search(r'\d{1,2}[-/]\d{1,2}[-/]\d{4}', query)
    if date_match:
        try: return pd.to_datetime(date_match.group(), dayfirst=True).date()
        except: return None
    if 'yesterday' in query.lower(): return (datetime.now() - timedelta(1)).date()
    if 'today' in query.lower(): return datetime.now().date()
    return None

def check_deficiencies(day_data):
    alerts = []
    for nutrient, threshold in RDA.items():
        daily_total = day_data[nutrient].sum()
        if daily_total < threshold:
            label = nutrient.replace('_g', '').replace('_mg', '').replace('_iu', '').replace('_', ' ').capitalize()
            alerts.append(f"⚠️ Low {label}: {daily_total:.1f} / {threshold}")
    return alerts



def get_timeframe_summary(df, username, months=1):

    df['date'] = pd.to_datetime(df['date'], dayfirst=True)

    end_date = df['date'].max()
    start_date = end_date - timedelta(days=30 * months)

    mask = (df['Username'].str.strip() == username) & \
           (df['date'] >= start_date) & \
           (df['date'] <= end_date)

    period_data = df[mask]

    if period_data.empty:
        return None, None, None

    total_days = int(period_data['date'].nunique())

    protein_total = float(period_data['protein_g'].sum())
    carbs_total = float(period_data['carbs_g'].sum())
    fat_total = float(period_data['fat_g'].sum())
    iron_total = float(period_data['iron_mg'].sum())
    calcium_total = float(period_data['calcium_mg'].sum())
    vitamin_a_total = float(period_data['vitamin_a_iu'].sum())
    vitamin_c_total = float(period_data['vitamin_c_mg'].sum())
    calories_total = float(period_data['calories'].sum())

    days = months * 30

    # TEXT REPORT (for chat)
    report_text = (
        f"📋 {months}-MONTH TOTAL CONSUMPTION\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📅 Total Days Logged: {total_days}\n"
        f"🔥 Total Calories: {calories_total:,.0f} kcal\n"
        f"💪 Total Protein: {protein_total:,.1f} g\n"
        f"🍞 Total Carbs: {carbs_total:,.1f} g\n"
        f"🥑 Total Fats: {fat_total:,.1f} g\n"
        f"🩸 Iron: {iron_total:.1f} mg\n"
        f"🦴 Calcium: {calcium_total:.1f} mg\n"
        f"👁️ Vitamin A: {vitamin_a_total:.0f} IU\n"
        f"🍊 Vitamin C: {vitamin_c_total:.1f} mg\n"
    )

    # CHART DATA
    chart_data = {
        "protein": round((protein_total / (RDA["protein_g"] * days)) * 100, 1),
        "carbs": round((carbs_total / (RDA["carbs_g"] * days)) * 100, 1),
        "fat": round((fat_total / (RDA["fat_g"] * days)) * 100, 1),
        "iron": round((iron_total / (RDA["iron_mg"] * days)) * 100, 1),
        "calcium": round((calcium_total / (RDA["calcium_mg"] * days)) * 100, 1),
        "vitamin_a": round((vitamin_a_total / (RDA["vitamin_a_iu"] * days)) * 100, 1),
        "vitamin_c": round((vitamin_c_total / (RDA["vitamin_c_mg"] * days)) * 100, 1),
    }

    # PDF DATA
    report_data = {
        "days": total_days,
        "calories": int(calories_total),
        "protein": protein_total,
        "carbs": carbs_total,
        "fat": fat_total,
        "iron": iron_total,
        "calcium": calcium_total,
        "vitamin_a": vitamin_a_total,
        "vitamin_c": vitamin_c_total
    }

    return report_text, chart_data, report_data


def generate_pdf_report(report, timeframe_text, filename="nutrition_report.pdf"):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import inch

    doc = SimpleDocTemplate(filename, pagesize=A4)
    elements = []

    # ====== TITLE STYLE ======
    title_style = ParagraphStyle(
        name='TitleStyle',
        fontSize=20,
        textColor=colors.HexColor("#2E7D32"),  # green
        spaceAfter=15
    )

    subtitle_style = ParagraphStyle(
        name='SubtitleStyle',
        fontSize=14,
        textColor=colors.grey,
        spaceAfter=20
    )

    elements.append(Paragraph("Nutrition Summary Report", title_style))
    elements.append(Paragraph(timeframe_text, subtitle_style))
    elements.append(Spacer(1, 0.3 * inch))

    # ====== TABLE DATA ======
    table_data = [
        ["Metric", "Value"],
        ["Total Days Logged", report["days"]],
        ["Total Calories (kcal)", report["calories"]],
        ["Protein (g)", report["protein"]],
        ["Carbohydrates (g)", report["carbs"]],
        ["Fats (g)", report["fat"]],
        ["Iron (mg)", report["iron"]],
        ["Calcium (mg)", report["calcium"]],
        ["Vitamin A (IU)", report["vitamin_a"]],
        ["Vitamin C (mg)", report["vitamin_c"]],
    ]

    table = Table(table_data, colWidths=[250, 200])

    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#2E7D32")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
        ('ALIGN', (1, 1), (1, -1), 'RIGHT'),
    ]))

    elements.append(table)

    doc.build(elements)

    return filename

@app.route('/')
def home():
    return render_template('login.html')


@app.route('/chatpage')
def chatpage():
    if 'user' not in session:
        return redirect('/')
    return render_template('new.html')


@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        username = request.form['username']
        password = request.form['password']

        conn = sqlite3.connect("users.db")
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username, password)
        )

        user = cursor.fetchone()
        conn.close()

        if user:
            session['user'] = username
            return redirect("/chatpage")
        else:
            return "Invalid Login"

    return render_template("login.html")

# @app.route('/')
# def home():
#     return render_template('new.html')

from flask import request

@app.route('/download-report')
def download_report():

    username = "Admin"

    # read months from frontend
    months = int(request.args.get("months", 1))

    report_text, chart, report_data = get_timeframe_summary(
        df_global,
        username,
        months=months
    )

    if report_data is None:
        return "No data found", 404

    title = f"Last {months} Month Total Consumption"

    filename = generate_pdf_report(report_data, title)

    return send_file(filename, as_attachment=True)


@app.route('/chat', methods=['POST'])
def chat():
    user_msg = request.json.get("message", "").lower().strip()
    msg_words = set(re.findall(r'\b\w+\b', user_msg)) 
    username = "Admin"
    
    # 1. GREETING & EXIT
    if msg_words & {'hi', 'hello', 'hey'} and len(msg_words) < 3:
        return jsonify({"response": "👋 Hello! I am your Nutrition AI. How can I help you today?"})
    
    if any(word in user_msg for word in ['bye', 'exit', 'goodbye', 'quit']):
        return jsonify({"response": "👋 Goodbye! Stay healthy!"})

    # if any(x in user_msg for x in ['3 month', '90 days', 'quarterly']):
    #     return jsonify({"response": get_three_month_summary(df_global, username)})
    
    # Logic for specific monthly summaries
    # if '1 month' in user_msg or 'last month' in user_msg:
    #     return jsonify({"response": get_timeframe_summary(df_global, username, months=1)})
        
    # if '2 month' in user_msg:
    #     return jsonify({"response": get_timeframe_summary(df_global, username, months=2)})
        
    # if any(x in user_msg for x in ['3 month', '90 days', 'quarterly']):
    #     return jsonify({"response": get_timeframe_summary(df_global, username, months=3)})
    
# DOWNLOAD REPORT SECTION

    # DOWNLOAD REPORT SECTION

    if "download" in user_msg and ("1 month" in user_msg or "last month" in user_msg):
        report_text, chart, report_data = get_timeframe_summary(df_global, username, months=1)
        filename = generate_pdf_report(report_data, "Last Month Total Consumption")
        return send_file(filename, as_attachment=True)

    if "download" in user_msg and "2 month" in user_msg:
        report_text, chart, report_data = get_timeframe_summary(df_global, username, months=2)
        filename = generate_pdf_report(report_data, "Last 2 Month Total Consumption")
        return send_file(filename, as_attachment=True)

    if "download" in user_msg and ("3 month" in user_msg or "90 days" in user_msg):
        report_text, chart, report_data = get_timeframe_summary(df_global, username, months=3)
        filename = generate_pdf_report(report_data, "Last 3 Month Total Consumption")
        return send_file(filename, as_attachment=True) 
    
    # 1 Month
    if '1 month' in user_msg or 'last month' in user_msg:
        # report, chart = get_timeframe_summary(df_global, username, months=1)
        report, chart, report_data = get_timeframe_summary(df_global, username, months=1)

        if report is None:
            return jsonify({"response": "❌ No data found for last month."})

        return jsonify({
            # "title": "Last Month Total Consumption",
            "response": report,
            "chart": chart
        })


# 2 Month
    if '2 month' in user_msg:
        #report, chart = get_timeframe_summary(df_global, username, months=2)
        report, chart, report_data = get_timeframe_summary(df_global, username, months=2)

        if report is None:
            return jsonify({"response": "❌ No data found for 2 months."})

        return jsonify({
            # "title": "Last 2 Months Total Consumption",
            "response": report,
            "chart": chart
        })


# 3 Month
    if any(x in user_msg for x in ['3 month', '90 days', 'quarterly']):
        #report, chart = get_timeframe_summary(df_global, username, months=3)
        report, chart, report_data = get_timeframe_summary(df_global, username, months=3)

        if report is None:
            return jsonify({"response": "❌ No data found for 3 months."})

        return jsonify({
            # "title": "Last 3 Months Total Consumption",
            "response": report,
            "chart": chart
        })
        
        

    # 2. DATA CHECKING
    if df_global is None: return jsonify({"response": "❌ Database not found."})
    target_date = extract_date(user_msg) or pd.to_datetime('23-08-2025', dayfirst=True).date()
    date_str = target_date.strftime('%d-%m-%Y')
    day_data = df_global[(df_global['Username'].str.strip() == username) & (df_global['date'].dt.date == target_date)]
    
   # --- FIXED: SPECIFIC MEAL RETRIEVAL ---
    meal_inquiry_triggers = {'what', 'which', 'list', 'show'}
    food_triggers = {'eat', 'ate', 'eaten', 'food', 'meals', 'had', 'have'}
    
    # Define MEAL_TYPES here if not defined at the top
    local_meal_types = ['breakfast', 'lunch', 'dinner', 'snack']
    
    if (msg_words & meal_inquiry_triggers) and (msg_words & food_triggers):
        # Ensure we aren't triggering the full report logic
        if not (msg_words & {'summary', 'report', 'stats', 'total', 'overview'}):
            if day_data.empty:
                return jsonify({"response": f"❌ No logs found for {date_str}."})
            
            # Check if a specific meal type was mentioned in the user's message
            requested_meal = next((m for m in local_meal_types if m in user_msg), None)
            
            if requested_meal:
                # Filter the day_data for that specific meal_type column
                meal_specific_data = day_data[day_data['meal_type'].str.lower() == requested_meal]
                
                if meal_specific_data.empty:
                    return jsonify({"response": f"❌ You didn't log any {requested_meal}** for {date_str}."})
                
                foods = ", ".join(meal_specific_data['foods'].tolist())
                return jsonify({"response": f"🍴 Your {requested_meal.capitalize()} on {date_str}: {foods}"})
            
            # If no specific meal (breakfast/lunch) was mentioned, list all food for the day
            all_foods = ", ".join(day_data['foods'].tolist())
            return jsonify({"response": f"🍴 On {date_str}, you had: {all_foods}"})

    # 3. HISTORY & SUMMARY
    history_triggers = {'summary', 'report', 'all', 'overview', 'eat', 'ate', 'eaten', 'food', 'meals', 'had'}
    if msg_words & history_triggers:
        if day_data.empty: return jsonify({"response": f"❌ No food logs found for {date_str}."})
        foods = ", ".join(day_data['foods'].tolist())
        deficiencies = check_deficiencies(day_data)
        resp = (f"📈 Nutrition Report for {date_str}:\n"
                f"🍴 You ate: {foods}\n"
                f"🔥 Calories: {day_data['calories'].sum():.0f} kcal\n"
                f"🍞 Carbs: {day_data['carbs_g'].sum():.1f}g\n"
                f"🥑 Fats: {day_data['fat_g'].sum():.1f}g\n"
                f"🩸 Iron: {day_data['iron_mg'].sum():.1f}mg\n"
                f"🦴 Calcium: {day_data['calcium_mg'].sum():.1f}mg\n"
                f"👁️ Vitamin A: {day_data['vitamin_a_iu'].sum():.0f} IU\n"
                f"🍊 Vitamin C: {day_data['vitamin_c_mg'].sum():.1f}mg")
        if deficiencies:
            resp += "\n" + "\n".join(deficiencies)
            nutrient = deficiencies[0].split(' ')[2].replace(':', '').lower()
            resp += f"\n\n💡  You have a deficiency, Would you like me to suggest a recipe to help with your {nutrient} intake?"
        return jsonify({"response": resp})

    # 4. RECIPE TRIGGERS
    recipe_triggers = {'recipe', 'cook', 'suggest', 'recommend', 'how'}
    if (msg_words & recipe_triggers) or "give me" in user_msg:
        # We handle this in the Fallback AI section now to keep it robust
        pass 
    
    # --- 4.5 DATE-WISE DEFICIENCY CHECK ---
    if 'deficiency' in user_msg or 'deficiencies' in user_msg:
        if day_data.empty:
            return jsonify({"response": f"❌ No logs found for {date_str} to check for deficiencies."})
        
        deficiencies = check_deficiencies(day_data)
        
        if not deficiencies:
            return jsonify({"response": f"✅ Great news! You met all your daily nutrient targets on {date_str}. No deficiencies found!"})
        
        # Prepare a clean list of deficiencies
        deficiency_list = "\n".join(deficiencies)
        nutrient_to_boost = deficiencies[0].split(' ')[2].replace(':', '').lower()
        
        return jsonify({
            "response": f"🔍 Deficiency Report for {date_str}:\n\n{deficiency_list}\n\n"
                        f"💡 Would you like me to suggest a recipe to help boost your {nutrient_to_boost} intake?"
        })

    # 5. PERSONAL NUTRIENT STATS
    found_nutrients = [k for k in NUTRIENT_MAP if k in user_msg]
    # IMPORTANT: Only trigger CSV search if they say "my", "me", "i", or "stats"
    personal_intent = msg_words & {'my', 'i', 'stats', 'total', 'logged', 'ate'}
    
    if found_nutrients and personal_intent:
        if day_data.empty: return jsonify({"response": f"❌ No logs for {date_str} to show your {found_nutrients[0]} stats."})
        resp = f"📊 Your Stats for {date_str}:\n"
        for n in found_nutrients:
            col, unit = NUTRIENT_MAP[n]
            resp += f"• {n.capitalize()}: {day_data[col].sum():.1f} {unit}\n"
        return jsonify({"response": resp})
    

    # 6. FINAL FALLBACK: GENERAL AI (Updated for high accuracy)
    try:
        api_key = os.environ.get("GROQ_API_KEY")
        client = Groq(api_key=api_key)
        
        system_instruction = (
            "You are a professional Nutritionist. "
            "If the user asks a health question (like Vitamin benefits), provide a scientific but simple and short answer. "
            "If they ask for a recipe, provide a healthy one with ingredients and steps. "
            "If they ask about their own data and you don't have it, tell them to ask for a 'Recipe Suggestion'."
            "If you fell that user ques inappropiate just divert and tell you are professinoal AI Nutrition Advisor ask related to health, nutrition, recipe, etc."
        )

        completion = client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_msg}
            ],
            model="llama-3.3-70b-versatile",
            temperature=0.6
        )
        return jsonify({"response": completion.choices[0].message.content})

    except Exception as e:
        print(f"DEBUG ERROR: {str(e)}")
        return jsonify({"response": "🤔 I'm having trouble with my AI brain. Try asking for a 'summary' or check your connection!"})

if __name__ == '__main__':
    app.run(
        #host="0.0.0.0",  # VERY IMPORTANT
        #port=5000,
        debug=True)
    