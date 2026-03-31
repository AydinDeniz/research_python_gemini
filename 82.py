import os
import pandas as pd
import plotly.express as px
import plotly.io as pio
from flask import Flask, render_template, request, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///expenses.db'
db = SQLAlchemy(app)

# --- Database Model ---
class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False)
    description = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    account = db.Column(db.String(50), nullable=False)

with app.app_context():
    db.create_all()

# --- Logic: CSV Parsing ---
def process_csv(file, account_name):
    # Note: CSV formats vary by bank. Adjust column names as needed.
    df = pd.read_csv(file)
    df['Date'] = pd.to_datetime(df['Date']).dt.date
    
    for _, row in df.iterrows():
        txn = Transaction(
            date=row['Date'],
            description=row['Description'],
            amount=float(row['Amount']),
            category=row.get('Category', 'Uncategorized'),
            account=account_name
        )
        db.session.add(txn)
    db.session.commit()

# --- Routes ---
@app.route('/')
def index():
    transactions = Transaction.query.all()
    if not transactions:
        return render_template('index.html', plot=None, recommendations=[])

    # Convert DB to DataFrame for Analysis
    df = pd.DataFrame([{
        'Date': t.date, 'Amount': t.amount, 
        'Category': t.category, 'Account': t.account
    } for t in transactions])

    # 1. Visualization: Spending by Category
    fig = px.pie(df, values='Amount', names='Category', title='Spending by Category')
    graph_html = pio.to_html(fig, full_html=False)

    # 2. Budget Recommendations
    # Logic: Suggest a budget 10% lower than the average monthly spend per category
    df['Month'] = pd.to_datetime(df['Date']).dt.to_period('M')
    monthly_avg = df.groupby(['Category', 'Month'])['Amount'].sum().groupby('Category').mean()
    
    recommendations = []
    for cat, avg in monthly_avg.items():
        recommendations.append({
            'category': cat,
            'avg_spend': round(avg, 2),
            'suggested': round(avg * 0.9, 2)
        })

    return render_template('index.html', plot=graph_html, recommendations=recommendations)

@app.route('/upload', methods=['POST'])
def upload():
    file = request.files['file']
    account = request.form['account']
    if file:
        process_csv(file, account)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
    
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Siemens Expense Tracker</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
</head>
<body class="container mt-5">
    <h1 class="mb-4">📊 Expense Tracker & Budgeter</h1>

    <div class="card p-4 mb-4">
        <h3>Upload Bank CSV</h3>
        <form action="/upload" method="post" enctype="multipart/form-data" class="row g-3">
            <div class="col-md-6">
                <input type="file" name="file" class="form-control" required>
            </div>
            <div class="col-md-4">
                <input type="text" name="account" placeholder="Account Name (e.g., Savings)" class="form-control" required>
            </div>
            <div class="col-md-2">
                <button type="submit" class="btn btn-primary w-100">Upload</button>
            </div>
        </form>
    </div>

    {% if plot %}
    <div class="row">
        <div class="col-md-7">
            {{ plot | safe }}
        </div>
        <div class="col-md-5">
            <h3>💡 Budget Recommendations</h3>
            <table class="table table-striped">
                <thead>
                    <tr><th>Category</th><th>Avg Spend</th><th>Target (90%)</th></tr>
                </thead>
                <tbody>
                    {% for rec in recommendations %}
                    <tr>
                        <td>{{ rec.category }}</td>
                        <td>${{ rec.avg_spend }}</td>
                        <td class="text-success"><strong>${{ rec.suggested }}</strong></td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
    {% else %}
    <p>No data available. Please upload a CSV to get started.</p>
    {% endif %}
</body>
</html>