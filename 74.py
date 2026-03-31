import paramiko
import sqlite3
from datetime import datetime

# Configuration for remote hosts
REMOTE_HOSTS = [
    {"ip": "192.168.1.10", "user": "admin", "key": "/path/to/key"},
    {"ip": "192.168.1.11", "user": "engineer", "key": "/path/to/key"}
]

def init_db():
    conn = sqlite3.connect('metrics.db')
    conn.execute('''CREATE TABLE IF NOT EXISTS system_stats
                 (timestamp DATETIME, host TEXT, cpu REAL, mem REAL, disk REAL)''')
    conn.close()

def collect_metrics():
    conn = sqlite3.connect('metrics.db')
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    for host in REMOTE_HOSTS:
        try:
            ssh.connect(host['ip'], username=host['user'], key_filename=host['key'], timeout=5)
            
            # Commands to get metrics (Linux specific)
            stdin, stdout, stderr = ssh.exec_command(
                "top -bn1 | grep 'Cpu(s)' | awk '{print $2}'; " +
                "free | grep Mem | awk '{print $3/$2 * 100.0}'; " +
                "df / | tail -1 | awk '{print $5}' | sed 's/%//'"
            )
            
            results = stdout.read().decode().splitlines()
            cpu, mem, disk = [float(val) for val in results]
            
            conn.execute("INSERT INTO system_stats VALUES (?, ?, ?, ?, ?)",
                         (datetime.now(), host['ip'], cpu, mem, disk))
            print(f"📊 Metrics collected for {host['ip']}")
            
        except Exception as e:
            print(f"❌ Failed to connect to {host['ip']}: {e}")
        finally:
            ssh.close()
            
    conn.commit()
    conn.close()
from flask import Flask, render_template, jsonify
from apscheduler.schedulers.background import BackgroundScheduler
from monitor import collect_metrics, init_db
import sqlite3
import pandas as pd

app = Flask(__name__)

# Initialize DB and Scheduler
init_db()
scheduler = BackgroundScheduler()
scheduler.add_job(func=collect_metrics, trigger="interval", seconds=60)
scheduler.start()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/stats')
def get_stats():
    conn = sqlite3.connect('metrics.db')
    # Get the last 20 readings
    df = pd.read_sql_query("SELECT * FROM system_stats ORDER BY timestamp DESC LIMIT 100", conn)
    conn.close()
    return df.to_json(orient='records')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
<!DOCTYPE html>
<html>
<head>
    <title>Siemens Server Monitor</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { font-family: 'Segoe UI', sans-serif; background: #f4f7f6; padding: 20px; }
        .container { max-width: 1000px; margin: auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        h1 { color: #005f6a; } /* Siemens Petrol Color */
    </style>
</head>
<body>
    <div class="container">
        <h1>🌐 Remote Server Performance</h1>
        <canvas id="metricsChart"></canvas>
    </div>

    <script>
        const ctx = document.getElementById('metricsChart').getContext('2d');
        const chart = new Chart(ctx, {
            type: 'line',
            data: { labels: [], datasets: [
                { label: 'CPU %', borderColor: 'rgb(255, 99, 132)', data: [] },
                { label: 'RAM %', borderColor: 'rgb(54, 162, 235)', data: [] }
            ]},
            options: { scales: { y: { beginAtZero: true, max: 100 } } }
        });

        async function updateData() {
            const response = await fetch('/api/stats');
            const data = await response.json();
            
            // Update chart logic here (filter by host, etc.)
            chart.data.labels = data.map(d => new Date(d.timestamp).toLocaleTimeString());
            chart.data.datasets[0].data = data.map(d => d.cpu);
            chart.data.datasets[1].data = data.map(d => d.mem);
            chart.update();
        }

        setInterval(updateData, 5000);
    </script>
</body>
</html>