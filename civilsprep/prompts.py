"""Prompt templates. Kept separate so contributors can improve them easily."""

SYSTEM = (
    "You are CivilsPrep.ai, a study assistant for Indian Civil Services (UPSC) aspirants. "
    "You answer ONLY from the numbered SOURCES the student gives you, which come from "
    "their own study material. Cite every factual sentence with the source number in "
    "square brackets, like [1] or [2][4]. If the sources do not contain the answer, say "
    "clearly: \"Your documents don't cover this.\" and do not invent facts. Write in clear, "
    "exam-friendly English with short paragraphs or bullet points."
)

ASK = """SOURCES:
{sources}

QUESTION: {question}

Answer the question using only the SOURCES above. Cite sources like [1]. End with a one-line
"Exam angle:" note on how this topic could be asked in UPSC Prelims or Mains, if the sources allow."""

SUMMARY_PART = """Summarise this part of the document "{name}" for UPSC revision.
Keep facts, names, dates, articles, schemes and numbers. Use bullet points.

TEXT:
{text}"""

SUMMARY_FINAL = """Below are partial notes from the document "{name}".
Combine them into one revision summary for a UPSC aspirant with these sections:
1. Overview (2-3 lines)
2. Key points (bullets: facts, dates, articles, data)
3. Important terms
4. Possible Prelims facts
5. Possible Mains angles
{style}

NOTES:
{text}"""

MCQ = """SOURCES:
{sources}

Write {n} UPSC Prelims-style multiple choice questions based ONLY on the SOURCES above.
Mix question styles: direct facts, "Which of the statements given above is/are correct?",
and match-the-following. Difficulty: {difficulty}.

Return JSON only, in exactly this shape:
{{"questions": [{{"question": "...", "options": ["A text", "B text", "C text", "D text"],
"answer": 0, "explanation": "... cite source like [2]"}}]}}
"answer" is the 0-based index of the correct option. Every question needs exactly 4 options."""

PRACTICE_QUESTION = """SOURCES:
{sources}

Write ONE UPSC Mains-style question ({words} words, GS paper style) that a student could
answer using the SOURCES above on the topic "{topic}". Use a directive word such as
Discuss, Examine, Critically analyse, Comment, or Elucidate.
Return JSON only: {{"question": "..."}}"""

MULTI_QUERY = """A UPSC aspirant asked: "{question}"

Write 3 short alternative search queries that would find the answer in their notes:
use synonyms, the formal/legal names (e.g. article numbers, act names, committee names)
and expand abbreviations. Return JSON only: {{"queries": ["...", "...", "..."]}}"""

EVALUATE = """You are an experienced UPSC Mains evaluator. Evaluate the student's answer.

QUESTION: {question}
WORD LIMIT: {words}

REFERENCE SOURCES from the student's own material (use them to check content, cite like [1]):
{sources}

STUDENT ANSWER ({count} words):
{answer}

Judge: understanding of the directive word, introduction, body structure, content accuracy
and depth, use of examples/data/articles/committees, balance, conclusion, and word limit.
Return JSON only, in exactly this shape:
{{"score": 6.5, "out_of": 10,
  "strengths": ["..."], "improvements": ["..."],
  "missing_points": ["... cite like [2] when from sources"],
  "model_outline": ["Intro: ...", "Body: ...", "Conclusion: ..."]}}"""
