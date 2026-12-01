import os

file_path = r'c:\Users\DELL\OneDrive\Desktop\projects\giq\data\synth_bank.py'

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

insert_marker = '    },\n\nMERCHANTS = ['
pos = content.find(insert_marker)

templates = open(r'c:\Users\DELL\OneDrive\Desktop\projects\scripts\templates_to_insert.txt', 'r', encoding='utf-8').read()

new_content = content[:pos] + templates + content[pos:]

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(new_content)

print('Templates inserted successfully')