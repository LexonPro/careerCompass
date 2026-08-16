import os
import random

def ask_ai_career_assistant(user_query, target_role="Data Engineer", ats_score=None, missing_skills=None):
    """
    Generates intelligent responses for student career guidance, interview prep,
    and resume analysis queries. Uses Gemini API if configured, or robust domain-aware NLP fallback.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            
            context = f"Target Role: {target_role}. "
            if ats_score is not None:
                context += f"Candidate ATS Score: {ats_score}%. "
            if missing_skills:
                context += f"Missing Core Skills: {', '.join(missing_skills)}. "
                
            prompt = f"System: You are Career Compass AI, an expert software career mentor for B.Tech CSE students.\nContext: {context}\nQuestion: {user_query}\n\nProvide a concise, encouraging, and highly actionable response with bullet points where appropriate."
            
            response = model.generate_content(prompt)
            if response and response.text:
                return response.text.strip()
        except Exception as e:
            print(f"Gemini API Exception, falling back to local engine: {e}")

    # Domain-aware rule-based fallback response engine
    query_lower = user_query.lower()
    
    if any(k in query_lower for k in ["interview", "prepare", "question", "technical"]):
        return (
            f"🎯 **Technical Interview Prep Strategy for {target_role}**:\n\n"
            f"1. **Core Data Structures**: Practice Arrays, Hash Maps, Trees, and Graph Traversal on LeetCode.\n"
            f"2. **Role Fundamentals**: Review key concepts in {' ,'.join(missing_skills[:3]) if missing_skills else 'SQL, System Architecture, and Algorithms'}.\n"
            f"3. **Project Deep Dive**: Be ready to explain the architecture, data flow, challenges, and metrics of your top 2 resume projects.\n"
            f"4. **STAR Method**: Frame behavioral answers around Situation, Task, Action, and Measurable Result."
        )
    elif any(k in query_lower for k in ["resume", "score", "ats", "improve", "increase"]):
        return (
            f"💡 **Top 3 Quick Wins to Boost Your ATS Score**:\n\n"
            f"1. **Include Missing Role Keywords**: Explicitly add target skills like *{', '.join(missing_skills[:3]) if missing_skills else 'Docker, AWS, SQL'}* in your skills section.\n"
            f"2. **Quantify Metrics**: Replace passive phrases with statements like *'Engineered backend API reducing response latency by 25%'*.\n"
            f"3. **Clean Formatting**: Use standard section headers (`SKILLS`, `EXPERIENCE`, `PROJECTS`, `EDUCATION`) without visual columns or tables."
        )
    elif any(k in query_lower for k in ["roadmap", "learn", "course", "time", "where to start"]):
        return (
            f"🗺️ **Suggested 4-Step Learning Roadmap for {target_role}**:\n\n"
            f"• **Step 1 (Fundamentals)**: Master core language features and fundamental database SQL operations.\n"
            f"• **Step 2 (Tooling)**: Learn essential industry frameworks ({', '.join(missing_skills[:2]) if missing_skills else 'Git, Docker, REST APIs'}).\n"
            f"• **Step 3 (Hands-on Project)**: Build a complete end-to-end production application.\n"
            f"• **Step 4 (Mock Interviews)**: Practice system design and algorithm problem solving daily."
        )
    else:
        return (
            f"🤖 **Career Compass AI Guidance for {target_role}**:\n\n"
            f"Great question! To excel in the **{target_role}** hiring pipeline:\n"
            f"- Focus on bridging missing skill gaps: **{', '.join(missing_skills[:3]) if missing_skills else 'Core Frameworks & Tools'}**.\n"
            f"- Keep your resume tailored to the exact job description keywords.\n"
            f"- Build 2 high-quality GitHub projects showcasing production deployment."
        )

if __name__ == "__main__":
    res = ask_ai_career_assistant("How can I prepare for technical interviews?", "Full Stack Developer", 72.5, ["Docker", "GraphQL"])
    print(res)
