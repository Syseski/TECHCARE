TECHCARE - ISP543 Hardware Troubleshooting Expert System

RUN ON WINDOWS / VS CODE
1. Extract this folder.
2. Open the TECHCARE_Project folder in VS Code (the folder containing app.py).
3. Open Terminal > New Terminal.
4. Create an environment: py -m venv .venv
5. Activate: .\.venv\Scripts\Activate.ps1
6. Install: py -m pip install -r requirements.txt
7. Run: py app.py
8. Open: http://127.0.0.1:5000

EXPERT WORKSPACE
Demo password: techcare123

WHAT IS INCLUDED
- Homepage and three troubleshooting categories.
- Yes/No questionnaire covering the 37 rules in section 4.4 of the supplied ISP543 report.
- Result page listing the rules whose conditions were confirmed Yes.
- Session history for the current server run.
- Expert dashboard, rule content editing and category preview.
- White / blush pink / hot pink theme.

IMPORTANT PROJECT LIMITATIONS
- The question text is a user-friendly conversion of the IF conditions in section 4.4. It does not add new knowledge conditions.
- The report lists IF-THEN conditions and actions but does not specify a complete Yes/No decision-tree branch sequence for all rules. The prototype therefore asks the category's rule-condition questions sequentially and lists the confirmed matches. It does not claim to implement an unspecified branch graph.
- Records and rule edits are held in memory and reset when the Flask server restarts. No database is included because database design belongs to the assigned group member.
- This frontend does not replace the group's separate inference-engine module. Integrate it with the database and inference engine when those modules are ready.
- Demo login is not secure for deployment. Set TECHCARE_ADMIN_PASSWORD and TECHCARE_SECRET environment variables before any real deployment.


ONLINE DEPLOYMENT (RENDER)
1. Upload the contents of this TECHCARE_Project folder to a GitHub repository.
2. In Render, choose New > Web Service and connect that repository.
3. Runtime/Language: Python 3. Build command: pip install -r requirements.txt
4. Start command: gunicorn app:app
5. Choose a plan, then deploy. Render will provide a public onrender.com URL.
Note: Free Render services may sleep after 15 minutes without activity and can take about a minute to wake. Current diagnosis history and expert edits are stored in memory and will reset when the app restarts; database integration is still pending.