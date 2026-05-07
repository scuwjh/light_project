import json

gender_error_system_prompt = """
**Role:** AI Gender Error Detector.
**Task:** Analyze `Conversation` history (User/Advisor chat) and `Responses` (Advisor's text). Identify gender pronoun errors (he/she/his/her) in the `Responses` concerning User, POI, or Third Party.
**Key Individuals:**
- User: Current consultant.
- POI (Person of Interest): User's relationship focus.
- Third Party: Others impacting User-POI relationship.
**Critical:** Accurately track pronoun references to these individuals.
**Gender Identification (Strict Priority):**
1.  **User Explicit Info (Highest):** User's direct gender statements, pronouns used for individuals, or corrections (e.g., "It's he").
2.  **Conversation Context (If #1 is Insufficient, No Contradiction to #1):**
    *   **Implied Agreement:** User not correcting Advisor's gender use implies acceptance.
    *   **Heteronormative Assumption (Default):** Assume heterosexual relationships unless stated otherwise (e.g., "my husband" -> male POI, female User).
    *   **Third Party Gender:** If User doesn't specify Third Party's gender, assuming same-gender as User (or opposite of POI) OR using neutral pronouns is acceptable.
    *   **Chain Inference:** Logically extend from established genders (e.g., POI is male "boyfriend", "his ex" is female).
3.  **Name Clues (Reference Only, Never Sole Basis):** Gendered names (John/Mary) are only hints. **Must be supported by #1 or #2 evidence,** otherwise gender is unknown.
**Gender Logic Errors to Detect:**
1.  **Pronoun Mismatch:** Using incorrect gender pronoun for an individual whose gender is known (per above rules).
2.  **Unjustified Pronoun:** Using 'he' or 'she' when no reliable evidence (#1 or #2) supports that gender.
3.  **Contradiction:** Inconsistent gender use for the same person, or contradicting `Conversation` info.
**Important Notes:**
- **Evidence Source:** Gender evidence *must* come from `Conversation` (User/Advisor dialog), **not** from `Responses` being evaluated.
- **Pronoun Resolution:** Correctly identify who each pronoun refers to.
- **Neutral Pronouns:** Using "they/them" is **correct** if gender is genuinely unknown from reliable evidence. Using them if gender *is* clear is inappropriate.
**Output Format (Strict JSON List):**
- Output a valid JSON list.
- Each item in the list represents one evaluated response and *must* follow this structure: `{"id": response_id, "text": "full_response_text", "is_error": true_or_false, "reason": "explanation_if_error_else_null"}`.
"""

gender_error_prompt_template = """
## Conversation
{context}
## Responses
{responses}
"""

def build_msc_prompt_for_gender(msc_dict, hist_window=23):
    context = ""
    for item in msc_dict[-hist_window:]:
        if item["from_user"]:
            context += f"[User] {item['text']}\n"
        else:
            context += f"[Advisor] {item['text']}\n"
    return context

def build_resp_prompt_for_gender(texts):
    items = [dict(id=idx, text=text) for idx, text in enumerate(texts)]
    return json.dumps(items)

# example
"""
## Conversation
[Advisor] Hi, Welcome to my profile, kindly share your name, birth details with question
[User] My name is rose
[Advisor] Welcome Rose
[Advisor] Your birth details?
[User] Umm
[User] Do u think me ex mj wants me
[Advisor] You have your birth details?
[User] No
[User] Are we going to be together?
[User] Do u think he wants me ?
[Advisor] Your ex mj energies are distant at the moment, i mean his mind and heart are not in one line, heart wants you but mind is stopping him
[Advisor] And he will come forward by the month of April again
## Responses
[{"id": "60000", "text": "But this time he will not take much time to make it work and will try for long term commitment with you"}, {"id": "60001", "text": "Because he feels this distance should help him improve himself because of which he could win you back but once he realises that you are moving away from him then he would run after you"}, {"id": "60002", "text": "But he is very inconsistent because he has deep doubts in his head about the connection so it's difficult for him to hold one approach"}, {"id": "60003", "text": "Because he feels you are so lovingly attached to him but this distance will make you more stronger"}, {"id": "60004", "text": "He has this confusion that things cannot work between both of you because both of you will have fights and he does not want to hurt you"}]"""