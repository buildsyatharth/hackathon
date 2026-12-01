import traceback
try:
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file('c:/Users/DELL/OneDrive/Desktop/projects/app/streamlit_app.py').run(timeout=30)
    r = at.sidebar.children[1]
    with open('probe_out.txt', 'w') as f:
        f.write('TYPE ' + type(r).__name__ + '\n')
        f.write('LABEL ' + repr(r.label) + '\n')
        f.write('METHODS ' + str([m for m in dir(r) if not m.startswith('_')]) + '\n')
except Exception as e:
    with open('probe_err.txt', 'w') as f:
        f.write(traceback.format_exc())
