import os, sys
def _here(*p): return os.path.join(os.path.dirname(os.path.abspath(__file__)), *p)
os.chdir(os.path.dirname(os.path.abspath(__file__)))
app_path = _here("app.py")
try:
    from streamlit.web.cli import main as st_main
except Exception:
    from streamlit.cli import main as st_main
sys.argv = ["streamlit","run",app_path,"--server.headless=true","--browser.gatherUsageStats=false"]
if __name__ == "__main__":
    st_main()
