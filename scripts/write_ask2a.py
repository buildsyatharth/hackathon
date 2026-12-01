import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

ask_content2 = '''

def generate_response(prompt: str, enriched_df, root_causes, actions, patterns, evaluation, cfg) -> str:
    """Generate a response based on the user's question and available data."""
    prompt_lower = prompt.lower()
    
    if any(kw in prompt_lower for kw in ["systemic", "top issue", "biggest problem"]):
        if root_causes:
            systemic = [rc for rc in root_causes if rc.get("is_systemic", False)]
            if systemic:
                top3 = sorted(systemic, key=lambda x: x["systemic_score"], reverse=True)[:3]
                resp = "🎯 **Top Systemic Issues:**\n\n"
                for i, rc in enumerate(top3, 1):
                    resp += f"{i}. **{rc['cluster_label']}** (Cluster {rc['cluster_id']})\n"
                    resp += f"   - Score: {rc['systemic_score']:.0f}/100\n"
                    resp += f"   - Type: {rc['root_cause_type'].replace('_', ' ').title()}\n"
                    resp += f"   - CNF Rate: {rc.get('closed_not_fixed_rate', 0)*100:.1f}%\n\n"
                return resp
        return "No systemic issues found in the current analysis."

    elif any(kw in prompt_lower for kw in ["trend", "trending", "growing", "increasing"]):
        if patterns:
            growing = [p for p in patterns if p.get("trend") == "growing"]
            if growing:
                top5 = sorted(growing, key=lambda x: x.get("growth_rate", 0), reverse=True)[:5]
                resp = "📈 **Growing Hotspots:**\n\n"
                for p in top5:
                    resp += f"- **{p['dimension']}: {p['value']}** - {p['count']} complaints, {p.get('growth_rate', 0)*100:.1f}% growth\n"
                return resp
        return "No growing trends detected in current patterns."

    elif any(kw in prompt_lower for kw in ["repeat", "recurring", "repeated"]):
        if root_causes:
            high_repeat = sorted(root_causes, key=lambda x: x.get("repeat_rate", 0), reverse=True)[:5]
            resp = "🔄 **Highest Repeat Rates:**\n\n"
            for rc in high_repeat:
                resp += f"- **{rc['cluster_label']}**: {rc.get('repeat_rate', 0)*100:.1f}% repeat rate\n"
            return resp
        return "No repeat rate data available."
'''

with open(os.path.join(views_dir, 'ask.py'), 'a', encoding='utf-8') as f:
    f.write(ask_content2)
print('ask.py part 2a done')