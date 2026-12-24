# Hawks Analytics Lab
Install Python 3.10+ on a computer. Open a terminal in this folder and run:

    python -m pip install -r requirements.txt
    python -m streamlit run app.py

Open the local URL printed by Streamlit. For phone access on the same trusted Wi-Fi, open the Network URL printed by Streamlit; firewall settings may need adjustment. Do not expose this server directly to the internet. The app fetches NBA Stats data on demand and caches for one hour. NBA endpoints may block some networks or hosting providers. This starter has not been live-tested against NBA endpoints. No API key is required by nba_api, but availability is not guaranteed. Proprietary metrics, automated reports, and opponent-adjusted impact are not included. Use the sidebar to change season, sample and section. Game logs and on/off use full season. Percentages in tables may be represented as fractions. Lineup minutes follow the source's units; verify before interpreting. 
