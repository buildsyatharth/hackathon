import os

views_dir = r'c:\Users\DELL\OneDrive\Desktop\projects\app\views'

ask_content3 = '''
    elif any(kw in prompt_lower for kw in ["action", "prevention", "recommend", "fix"]):
        if actions:
            p1_actions = [a for a in actions if a.get("priority") == "P1"]
            resp = f"🛡️ **Prevention Actions ({len(actions)} total, {len(p1_actions)} P1):**\n\n"
            for a in actions[:5]:
                resp += f"- **[{a.get('priority', 'P3')}] {a['action_id']}**: {a['title']}\n"
                resp += f"  {a.get('description', '')[:100]}...\n\n"
            if len(actions) > 5:
                resp += f"... and {len(actions) - 5} more actions."
            return resp
        return "No prevention actions generated yet. Run the prevention pipeline step."

    elif any(kw in prompt_lower for kw in ["how many", "count", "total", "volume", "this month", "this week"]):
        if enriched_df is not None:
            total = len(enriched_df)
            if "date_received" in enriched_df.columns:
                import pandas as pd
                df = enriched_df.copy()
                df["date_received"] = pd.to_datetime(df["date_received"])
                this_month = df[df["date_received"].dt.to_period("M") == pd.Timestamp.now().to_period("M")]
                resp = f"📊 **Complaint Volume:**\n\n"
                resp += f"- Total: {total:,}\n"
                resp += f"- This Month: {len(this_month):,}\n"
                resp += f"- Open: {len(df[df['status_group']=='open']):,}\n"
                return resp
            return f"Total complaints: {total:,}"
        return "No complaint data available."

    elif any(kw in prompt_lower for kw in ["evaluation", "recall", "accuracy", "score", "performance"]):
        if evaluation:
            resp = "✅ **Pattern Detection Evaluation:**\n\n"
            resp += f"- **Recall**: {evaluation.get('recall', 0)*100:.0f}% ({evaluation.get('planted_found', 0)}/{evaluation.get('planted_total', 0)} planted patterns found)\n"
            resp += f"- **Red Herrings Ignored**: {evaluation.get('red_herring_flagged', 0)}/{evaluation.get('red_herring_total', 0)}\n"
            resp += f"- **Type Accuracy**: {evaluation.get('type_accuracy', 0)*100:.0f}%\n"
            resp += f"- **Clusters Analyzed**: {evaluation.get('clusters_analyzed', 0)}\n"
            return resp
        return "No evaluation data available."

    elif any(kw in prompt_lower for kw in ["category", "categories", "breakdown"]):
        if enriched_df is not None and "category" in enriched_df.columns:
            cats = enriched_df["category"].value_counts()
            resp = "🏷️ **Category Breakdown:**\n\n"
            for cat, count in cats.items():
                resp += f"- {cat}: {count:,} ({count/len(enriched_df)*100:.1f}%)\n"
            return resp
        return "No category data available."

    else:
        # Generic response with data summary
        parts = []
        if enriched_df is not None:
            parts.append(f"📊 {len(enriched_df):,} complaints loaded")
        if root_causes:
            systemic = sum(1 for rc in root_causes if rc.get("is_systemic", False))
            parts.append(f"🎯 {len(root_causes)} root causes ({systemic} systemic)")
        if actions:
            parts.append(f"🛡️ {len(actions)} prevention actions")
        if patterns:
            parts.append(f"🔥 {len(patterns)} hotspots")
        if evaluation:
            parts.append(f"✅ Evaluation: {evaluation.get('recall', 0)*100:.0f}% recall")
        
        return "I can help you with:\n\n" + "\n".join(f"- {p}" for p in parts) + "\n\nTry asking: 'What are the top systemic issues?' or 'Show me trending categories'"
'''

with open(os.path.join(views_dir, 'ask.py'), 'a', encoding='utf-8') as f:
    f.write(ask_content3)
print('ask.py part 2b done')