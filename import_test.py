with open('import_test_started.txt', 'w') as f:
    f.write('started')
try:
    import streamlit as st
    with open('import_ok.txt', 'w') as f:
        f.write('streamlit imported OK')
except Exception as e:
    with open('import_err.txt', 'w') as f:
        f.write(str(e))