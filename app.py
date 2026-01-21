from flask import Flask, render_template, request, jsonify
from google.cloud import spanner
import google.generativeai as genai
import json
import os

from google.cloud import bigquery

app = Flask(__name__)

# GCP Spanner Configuration
PROJECT_ID = "zabbix-dev-5c68"
INSTANCE_ID = "zbx-spanner"
DATABASE_ID = "zbx_metrics"

# Initialize Spanner Client
spanner_client = spanner.Client(project=PROJECT_ID)
instance = spanner_client.instance(INSTANCE_ID)
database = instance.database(DATABASE_ID)

# Initialize BigQuery Client
bq_client = bigquery.Client(project=PROJECT_ID)


# Configure Gemini AI
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel('gemini-2.5-flash')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/chatbot')
def chatbot_page():
    """Chatbot page"""
    return render_template('chatbot.html')

@app.route('/webhooks')
def webhooks():
    """Webhook Events page - uses AlertWebhook table"""
    try:
        query = """
            SELECT row_id, event_id, clock, status, severity, host, name, source, schema_version, raw_str
            FROM AlertWebhook
            ORDER BY clock DESC
            LIMIT 100
        """
        
        with database.snapshot() as snapshot:
            results = snapshot.execute_sql(query)
            data = []
            for row in results:
                data.append({
                    'row_id': row[0],
                    'event_id': row[1],
                    'clock': row[2],
                    'status': row[3],
                    'severity': row[4],
                    'host': row[5],
                    'name': row[6],
                    'source': row[7],
                    'schema_version': row[8],
                    'raw_str': row[9]
                })
        
        return render_template('webhooks.html', data=data)
    
    except Exception as e:
        print(f"ERROR in webhooks route: {str(e)}")
        import traceback
        print(traceback.format_exc())
        # Return with empty data if error
        return render_template('webhooks.html', data=[])

@app.route('/performance')
def performance():
    """Performance History page - uses PerformanceHistory table"""
   

    # Cloud Spanner Client version
    query = """
        SELECT host, item_name, value, clock_ts
        FROM PerformanceHistory
        ORDER BY clock_ts DESC
        LIMIT 100
    """
    """
    with database.snapshot() as snapshot:
        results = snapshot.execute_sql(query)
        data = []
        for row in results:
            data.append({
                'host': row[0],
                'item_name': row[1],
                'value': row[2],
                'clock_ts': row[3]
            })
    """

    # BigQuery Client version
    try:
        query = (
            'SELECT '
            'h.host AS host, '
            'i.name AS item_name, '
            'CAST(hi.value AS FLOAT64) AS value, '
            'TIMESTAMP_SECONDS(hi.clock) AS clock_ts '
            'FROM `zabbix-dev-5c68.zabbix.history` hi '
            'JOIN `zabbix-dev-5c68.zabbix.items` i '
            'ON hi.itemid = i.itemid '
            'JOIN `zabbix-dev-5c68.zabbix.hosts` h '
            'ON i.hostid = h.hostid '
            'UNION ALL '
            'SELECT '
            'h.host AS host, '
            'i.name AS item_name, '
            'CAST(hu.value AS FLOAT64) AS value,'
            'TIMESTAMP_SECONDS(hu.clock) AS clock_ts '
            'FROM `zabbix-dev-5c68.zabbix.history_uint` hu '
            'JOIN `zabbix-dev-5c68.zabbix.items` i '
            'ON hu.itemid = i.itemid '
            'JOIN `zabbix-dev-5c68.zabbix.hosts` h '
            'ON i.hostid = h.hostid '
            'LIMIT 100 '
        )
        query_job = bq_client.query(query)
        results = query_job.result()

        print("Query Finished!")
        # print(results)

        data = []
        for row in results:
            data.append({
                'host': row.host,
                'item_name': row.item_name,
                'value': row.value,
                'clock_ts': row.clock_ts
            })

        # print(data)
    
    except Exception as e:
        print("Error in /performance:")
        print(e)
    return render_template('performance.html', data=data)

@app.route('/network')
def network():
    """Network Topology page - uses SysmapsLinksExpanded table"""
    try:
        
        # Cloud Spanner Client version
        query = """
            SELECT linkid, sysmapid, link_label, elementid1, host1, ip1, 
                   latency1_sec, latency1_ms, host1_problems, elementid2, host2, ip2,
                   latency2_sec, latency2_ms, host2_problems, link_trigger_problems, drawtype, color
            FROM SysmapsLinksExpanded
            LIMIT 100
        """
        """
        with database.snapshot() as snapshot:
            results = snapshot.execute_sql(query)
            data = []
            for row in results:
                data.append({
                    'linkid': row[0],
                    'sysmapid': row[1],
                    'link_label': row[2],
                    'selementid1': row[3],
                    'host1': row[4],
                    'ip1': row[5],
                    'latency1_sec': row[6],
                    'latency1_ms': row[7],
                    'host1_problems': row[8],
                    'selementid2': row[9],
                    'host2': row[10],
                    'ip2': row[11],
                    'latency2_sec': row[12],
                    'latency2_ms': row[13],
                    'host2_problems': row[14],
                    'link_trigger_problems': row[15],
                    'drawtype': row[16],
                    'color': row[17]
                })
        """

        # BigQuery Client version
        try:
            query = (
            '    WITH latency AS ( '
            'SELECT '
            '    itmp.hostid, '
            '    hval.value AS latency_sec, '
            '    hval.value * 1000 AS latency_ms, '
            '    ROW_NUMBER() OVER (PARTITION BY itmp.hostid ORDER BY hval.clock DESC) AS rn '
            'FROM `zabbix-dev-5c68.zabbix.items` itmp '
            'JOIN `zabbix-dev-5c68.zabbix.history` hval '
            '    ON hval.itemid = itmp.itemid '
            "WHERE itmp.key_ LIKE '%icmppingsec%' "
            '), '
            'problems AS ( '
            'SELECT '
            '    itf.hostid, '
            '    COUNT(*) AS problem_count '
            'FROM `zabbix-dev-5c68.zabbix.problem` p '
            'JOIN `zabbix-dev-5c68.zabbix.triggers` t '
            '    ON t.triggerid = p.objectid '
            'JOIN `zabbix-dev-5c68.zabbix.functions` f '
            '    ON f.triggerid = t.triggerid '
            'JOIN `zabbix-dev-5c68.zabbix.items` itf '
            '    ON itf.itemid = f.itemid '
            'WHERE p.r_eventid IS NULL AND t.value = 1 AND t.status = 0 '
            'GROUP BY itf.hostid '
            '), '
            'link_triggers AS ( '
            'SELECT '
            '    lt.linkid, '
            '    COUNT(p2.eventid) AS trigger_problems '
            'FROM `zabbix-dev-5c68.zabbix.sysmaps_link_triggers` lt '
            'JOIN `zabbix-dev-5c68.zabbix.triggers` t2 '
            '    ON t2.triggerid = lt.triggerid '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.problem` p2 '
            '    ON p2.objectid = t2.triggerid AND p2.r_eventid IS NULL '
            'WHERE t2.value = 1 AND t2.status = 0 '
            'GROUP BY lt.linkid '
            ') '
            'SELECT '
            'CAST(l.linkid AS INT64) AS linkid, '
            'CAST(l.sysmapid AS INT64) AS sysmapid, '
            'l.label AS link_label, '
            'CAST(e1.elementid AS INT64) AS elementid1, '
            'h1.host AS host1, ' 
            'hi1.ip AS ip1, '
            'lh1.latency_sec AS latency1_sec, '
            'lh1.latency_ms AS latency1_ms, '
            'COALESCE(p1.problem_count, 0) AS host1_problems, '
            'CAST(e2.elementid AS INT64) AS elementid2, '
            'h2.host AS host2, '
            'hi2.ip AS ip2, '
            'lh2.latency_sec AS latency2_sec, '
            'lh2.latency_ms AS latency2_ms, '
            'COALESCE(p2.problem_count, 0) AS host2_problems, '
            'COALESCE(lt.trigger_problems, 0) AS link_trigger_problems, '
            'CAST(l.drawtype AS INT64) AS drawtype, '
            'l.color AS color '
            'FROM `zabbix-dev-5c68.zabbix.sysmaps_links` l '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.sysmaps_elements` e1 '
            'ON l.selementid1 = e1.selementid '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.sysmaps_elements` e2 '
            'ON l.selementid2 = e2.selementid '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.hosts` h1 '
            'ON e1.elementtype = 0 AND e1.elementid = h1.hostid '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.hosts` h2 '
            'ON e2.elementtype = 0 AND e2.elementid = h2.hostid '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.interface` hi1 '
            'ON hi1.hostid = h1.hostid AND hi1.main = 1 '
            'LEFT JOIN `zabbix-dev-5c68.zabbix.interface` hi2 ' 
            'ON hi2.hostid = h2.hostid AND hi2.main = 1 '
            'LEFT JOIN latency lh1 '
            'ON lh1.hostid = h1.hostid AND lh1.rn = 1 '
            'LEFT JOIN latency lh2 '
            'ON lh2.hostid = h2.hostid AND lh2.rn = 1 '
            'LEFT JOIN problems p1 '
            'ON p1.hostid = h1.hostid '
            'LEFT JOIN problems p2 '
            'ON p2.hostid = h2.hostid '
            'LEFT JOIN link_triggers lt ' 
            'ON lt.linkid = l.linkid '
            'WHERE l.sysmapid = 5 '
            'LIMIT 100 '
            )
            query_job = bq_client.query(query)
            results = query_job.result()

            print("Query Finished!")
            # print(results)

            data = []
            for row in results:
                data.append({
                    'linkid': row[0],
                    'sysmapid': row[1],
                    'link_label': row[2],
                    'selementid1': row[3],
                    'host1': row[4],
                    'ip1': row[5],
                    'latency1_sec': row[6],
                    'latency1_ms': row[7],
                    'host1_problems': row[8],
                    'selementid2': row[9],
                    'host2': row[10],
                    'ip2': row[11],
                    'latency2_sec': row[12],
                    'latency2_ms': row[13],
                    'host2_problems': row[14],
                    'link_trigger_problems': row[15],
                    'drawtype': row[16],
                    'color': row[17]
                })

            # print(data)
        
        except Exception as e:
            print("Error in /network:")
            print(e)

        return render_template('network.html', data=data)
    
    except Exception as e:
        print(f"ERROR in network route: {str(e)}")
        import traceback
        print(traceback.format_exc())
        # Return with empty data if error
        return render_template('network.html', data=[])

@app.route('/api/analyze', methods=['POST'])
def analyze():
    """AI Analysis endpoint - menggunakan row_id untuk mengambil data yang tepat"""
    try:
        data = request.json
        row_id = data.get('row_id')
        table_name = data.get('table', 'AlertWebhook')  # Default to AlertWebhook for webhooks
        
        if not row_id:
            return jsonify({'error': 'row_id is required'}), 400
        
        # Query berdasarkan row_id untuk memastikan data yang benar
        if table_name == 'AlertWebhook':
            query = """
                SELECT row_id, event_id, clock, status, severity, host, name, source, raw_str
                FROM AlertWebhook
                WHERE row_id = @row_id
            """
        elif table_name == 'PerformanceHistory':
            query = """
                SELECT host, item_name, value, clock_ts
                FROM PerformanceHistory
                WHERE row_id = @row_id
            """
        elif table_name == 'SysmapsLinksExpanded':
            query = """
                SELECT linkid, host1, host2, link_label, host1_problems, host2_problems
                FROM SysmapsLinksExpanded
                WHERE row_id = @row_id
            """
        else:
            return jsonify({'error': 'Invalid table name'}), 400
        
        # Execute query dengan parameter row_id
        with database.snapshot() as snapshot:
            results = snapshot.execute_sql(
                query,
                params={'row_id': row_id},
                param_types={'row_id': spanner.param_types.STRING}
            )
            
            row_data = None
            for row in results:
                if table_name == 'AlertWebhook':
                    row_data = {
                        'row_id': row[0],
                        'event_id': row[1],
                        'clock': row[2],
                        'status': row[3],
                        'severity': row[4],
                        'host': row[5],
                        'name': row[6],
                        'source': row[7],
                        'raw_str': row[8]
                    }
                elif table_name == 'PerformanceHistory':
                    row_data = {
                        'host': row[0],
                        'item_name': row[1],
                        'value': row[2],
                        'clock_ts': row[3]
                    }
                elif table_name == 'SysmapsLinksExpanded':
                    row_data = {
                        'linkid': row[0],
                        'host1': row[1],
                        'host2': row[2],
                        'link_label': row[3],
                        'host1_problems': row[4],
                        'host2_problems': row[5]
                    }
                break
        
        if not row_data:
            return jsonify({'error': 'Data not found for the given row_id'}), 404
        
        # Generate AI analysis menggunakan Gemini
        if GEMINI_API_KEY and row_data:
            prompt = generate_analysis_prompt(row_data, table_name)
            response = model.generate_content(prompt)
            analysis = response.text
        else:
            analysis = "AI analysis is not available. Please configure GEMINI_API_KEY."
        
        return jsonify({
            'success': True,
            'data': row_data,
            'analysis': analysis
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/chatbot', methods=['POST'])
def chatbot():
    """Chatbot endpoint yang terhubung dengan AlertWebhook data"""
    try:
        data = request.json
        user_message = data.get('message', '').strip()
        
        if not user_message:
            return jsonify({'error': 'Message is required'}), 400
        
        if not GEMINI_API_KEY:
            return jsonify({'error': 'Chatbot is not available. Please configure GEMINI_API_KEY.'}), 500
        
        # Ambil data dari AlertWebhook untuk context
        with database.snapshot() as snapshot:
            query = """
                SELECT event_id, clock, status, severity, host, name, source
                FROM AlertWebhook
                ORDER BY clock DESC
                LIMIT 50
            """
            results = snapshot.execute_sql(query)
            alert_data = []
            for row in results:
                alert_data.append({
                    'event_id': row[0],
                    'clock': row[1],
                    'status': row[2],
                    'severity': row[3],
                    'host': row[4],
                    'name': row[5],
                    'source': row[6]
                })
        
        # Buat context untuk chatbot
        alert_summary = f"\nCurrent Alerts in Database (Latest 50):\n"
        problem_count = sum(1 for a in alert_data if a['status'] == 'PROBLEM')
        solved_count = sum(1 for a in alert_data if a['status'] == 'SOLVED')
        
        alert_summary += f"- Total Alerts: {len(alert_data)}\n"
        alert_summary += f"- Problem Alerts: {problem_count}\n"
        alert_summary += f"- Solved Alerts: {solved_count}\n\n"
        
        # Tambahkan beberapa alert terbaru sebagai context
        alert_summary += "Recent Alerts:\n"
        for i, alert in enumerate(alert_data[:10], 1):
            alert_summary += f"{i}. [{alert['status']}] {alert['name']} on {alert['host']} (Severity: {alert['severity']})\n"
        
        # System prompt untuk chatbot
        system_prompt = f"""You are a Zabbix Monitoring Assistant chatbot. Your role is to help users understand and manage Zabbix alerts and monitoring data.

IMPORTANT RULES:
1. You can ONLY answer questions related to Zabbix monitoring, alerts, infrastructure monitoring, network operations, and related technical topics.
2. If the user asks about anything unrelated to Zabbix or monitoring (like food, movies, personal topics, etc.), you MUST respond with: "Maaf, saya hanya dapat menjawab pertanyaan yang berkaitan dengan Zabbix monitoring dan alert system. Silakan tanyakan tentang alert, performance, network, atau monitoring lainnya."
3. Use the alert data below as context to answer questions about current system status.
4. Be concise, clear, and helpful in Indonesian or English based on user's language.
5. Provide actionable insights when discussing alerts or problems.

{alert_summary}

User Question: {user_message}
"""
        
        # Generate response menggunakan Gemini
        response = model.generate_content(system_prompt)
        bot_response = response.text
        
        return jsonify({
            'success': True,
            'message': bot_response,
            'alert_context': {
                'total_alerts': len(alert_data),
                'problem_count': problem_count,
                'solved_count': solved_count
            }
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def generate_analysis_prompt(data, table_name):
    """Generate prompt untuk Gemini AI berdasarkan table dan data"""
    if table_name == 'AlertWebhook':
        status = data.get('status', 'UNKNOWN')
        severity = data.get('severity', 'UNKNOWN')
        
        prompt = f"""
Analyze the following Zabbix webhook alert event:

Event ID: {data.get('event_id')}
Status: {status}
Severity: {severity}
Host: {data.get('host')}
Alert Name: {data.get('name')}
Source: {data.get('source')}
Time: {data.get('clock')}

Raw Data: {data.get('raw_str')}

Please provide:
1. 🔍 Root Cause Analysis - What is the most likely root cause of this alert?
2. 💼 Business Impact - What is the potential business impact?
3. ⚡ Recommended Actions - What immediate steps should be taken?
4. 🔮 Prevention - How can similar issues be prevented in the future?

Format your response with clear sections and be specific to the {status} status and {severity} severity level.
"""
    
    elif table_name == 'PerformanceHistory':
        prompt = f"""
Analyze the following performance metric:

Host: {data.get('host')}
Metric: {data.get('item_name')}
Value: {data.get('value')}
Timestamp: {data.get('clock_ts')}

Please provide:
1. 📊 Metric Assessment - Is this value normal or concerning?
2. 🎯 Performance Impact - What does this metric indicate about system health?
3. 💡 Optimization Recommendations - How can performance be improved?
4. 📈 Trend Analysis - What patterns or trends should be monitored?
"""
    
    elif table_name == 'SysmapsLinksExpanded':
        prompt = f"""
Analyze the following network topology link:

Link ID: {data.get('linkid')}
Connection: {data.get('host1')} ↔ {data.get('host2')}
Label: {data.get('link_label')}
Host1 Problems: {data.get('host1_problems')}
Host2 Problems: {data.get('host2_problems')}

Please provide:
1. 🌐 Network Health - What is the health status of this network link?
2. ⚠️ Problem Analysis - Analyze the problems affecting both hosts
3. 🔧 Troubleshooting Steps - What steps should be taken to resolve issues?
4. 🛡️ Network Resilience - How can network reliability be improved?
"""
    
    return prompt

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
