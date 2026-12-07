# Super Tutor vs. Other SAT Prep Resources

## Quick Comparison

| Feature | Super Tutor | Khan Academy | PrepQuest / Commercial | Bluebook (Official) |
|---------|-------------|--------------|------------------------|---------------------|
| **Privacy** | 100% local, no account | Account required, data on Google servers | Account required, data on their servers | Account required, College Board servers |
| **AI Tutor** | Your choice: Claude, ChatGPT, Gemini, local | Khanmigo (GPT-4 based, limited) | Varies, often proprietary | None |
| **Question Sources** | Your PDFs + starter set + CB exports you own | Official CB partnership (limited pool) | Proprietary, often recycled | Official CB questions only |
| **Cost** | Free (bring your own AI key) | Free | $200-2000+/course | Free |
| **Offline** | ✅ Fully offline after setup | ❌ Requires internet | ❌ Requires internet | ❌ Requires internet |
| **Data Ownership** | You own everything | Google owns your data | Company owns your data | College Board owns your data |
| **Custom Questions** | ✅ Upload any PDF you own | ❌ Fixed curriculum | ❌ Fixed curriculum | ❌ Fixed pool |
| **Study Plan** | Adaptive, AI-powered, you control rules | Fixed mastery system | Usually fixed or lightly adaptive | None |
| **Desmos Integration** | ✅ Native, auto-opens on wide screens | ✅ Embedded | Varies | ✅ Native |
| **Mistake Analysis** | You tag reasons, AI learns patterns | Basic "review later" | Varies | None |
| **Pacing/Timing** | Real-time vs. test pace, per-skill | Basic timing | Varies | Test-day simulation only |

---

## What Makes Super Tutor Unique

### 1. **True Privacy & Data Sovereignty**
- **No accounts, no cloud, no tracking** — Everything lives in one folder on your computer (`~/Library/Application Support/Super Tutor/`)
- **API keys never leave your machine** — Stored in `secrets.json` (chmod 600) or OS keychain
- **You choose your AI** — Claude Code subscription, Anthropic/OpenAI/Gemini API keys, or local Ollama
- **No analytics, no telemetry** — The app doesn't phone home

### 2. **Your Questions, Your Way**
- **Upload any PDF you legally own** — Textbooks, practice tests, tutor packets, class handouts
- **AI files them by skill automatically** — No manual sorting
- **College Board PDF exports import perfectly** — Official questions become first-class citizens with equations as inline images, graphs separated from text, underlines preserved
- **Starter set included** — Original questions so it works out of the box

### 3. **AI Tutor That Actually Helps (Not Just Gives Answers)**
- **Never gives away open questions** — Enforced at the system prompt level with leak detection
- **Sees exactly what you see** — Question text, images, your calculator expressions, official explanation
- **Remembers context** — "Earlier you struggled with circle sectors, this is similar because..."
- **Can change your study plan** — "Focus only on hard geometry for the next 2 weeks" → actually rewrites the plan
- **Builds custom problem sets** — "5 hard Desmos regression questions about exponential decay" → creates gradable questions with Desmos methods
- **Multiple personalities** — Socratic, Direct, Encouraging, Minimalist styles

### 4. **Adaptive Study Plan You Control**
- **Roadmap shows exactly where you are** — 29 skills across 4 domains, checkpoint quizzes, area tests
- **Skill completion = 4 of last 5 right** — Configurable (3 of 4, 5 of 7, etc.)
- **Natural language instructions** — "Test in 2 weeks, only hard problems, skip grammar" → AI rewrites plan
- **Fast-track mode** — Skip skills you already know
- **Defer stuck skills** — Come back later without breaking the chain

### 5. **Mistake Learning Loop**
- **You tag every miss** — "Misread question", "Algebra error", "Forgot formula", "Running out of time", etc.
- **AI analyzes patterns** — "You're losing 40% of points to algebra errors on medium problems"
- **Targeted practice** — "Give me problems where I made algebra errors last month"
- **Still-learning flag** — After 3+ hints on a question, it's marked for review

### 6. **Real Pacing Intelligence**
- **Per-skill timing vs. test pace** — "You take 2:15 on hard circles; test allows 1:35"
- **Slowest question types identified** — Know exactly where to speed up
- **Timing notes on every answer** — "Rushed", "Over time", "Way over" with specific tips
- **Game plan for test day** — AI writes your personalized strategy from real data

### 7. **Desmos-Native Workflow**
- **Auto-opens on wide screens** (≥1600px) — No manual clicking
- **Calculator state shared with tutor** — "I typed y=2x+1 and y=-x+3" → tutor sees it
- **Step-by-step Desmos methods** — Official questions include "How to do it on Desmos"
- **AI can write Desmos expressions** — "Plot this" → tutor sends expressions to calculator

### 8. **Built for the Digital SAT Format**
- **Reading & Writing: split passage/question** — Passage left, question right like real test
- **Math: equations as inline images** — Sized to match text, vertical alignment perfect
- **Grid-in: mixed numbers preserved** — "1 1/2" stays "1 1/2", not "1.5"
- **Graph/table questions: figure separate from text** — Highlightable text + zoomable figure

---

## Comparison: PrepQuest.org Specifically

| Aspect | PrepQuest | Super Tutor |
|--------|-----------|-------------|
| **Business Model** | Subscription/course sales | Free, open-source, you bring AI |
| **Questions** | Proprietary, fixed pool | Your PDFs + CB exports + starter |
| **AI** | Likely proprietary/limited | Your choice of best models |
| **Privacy** | Tracks everything for "analytics" | Zero tracking, local-only |
| **Customization** | Fixed curriculum | Full control via natural language |
| **Offline** | No | Yes |
| **Data Portability** | Export CSV at best | Full SQLite + JSON, your schema |
| **Cost** | ~$200-500 | Free (API costs only) |

---

## How to Position Super Tutor

### For Students:
> "The only SAT app where **you own your data**, **you choose your AI**, and **you can use any practice material you already have**. No subscription, no account, no compromise."

### For Parents:
> "No student data leaves your computer. No recurring charges. Works with the official College Board practice tests you already bought."

### For Tutors:
> "Upload your proprietary materials, give each student a personalized build. Your questions never touch our servers because there are no servers."

### For Privacy Advocates:
> "Local-first architecture. SQLite database. JSON exports. API keys in OS keychain. Open source. Auditable."

---

## Competitive Advantages Summary

1. **Unbeatable privacy** — Local-first is a moat cloud apps can't cross
2. **Unlimited question supply** — Any PDF you own becomes practice material
3. **Best AI models** — Not locked to one provider; upgrade when better models release
4. **True adaptivity** — Natural language plan control, not just "harder/easier"
4. **Mistake taxonomy** — You define why you missed it; AI finds patterns
5. **Desmos integration** — Native, not an afterthought
6. **Open source** — Community can extend, audit, fork
7. **Zero marginal cost** — After setup, only API usage fees (or free with Claude Code)

---

## Potential Weaknesses (Honest Assessment)

| Weakness | Mitigation |
|----------|------------|
| Requires technical setup (Python/Node) | Desktop installers for Mac/Windows |
| No mobile app | PWA works on mobile browsers; Electron wraps desktop |
| API costs (if not using Claude Code) | ~$5-20/month typical; free tier available |
| No live classes/community | Focus on self-paced; Discord/Reddit for community |
| College Board questions not included | Import your own CB PDF exports legally |

---

## The "Why Now" Story

The digital SAT (2024+) changed everything:
- **Adaptive modules** → Need per-skill mastery tracking
- **Desmos built-in** → Need native calculator workflow
- **Shorter passages** → Need split passage/question UI
- **No more paper** → Need digital-first practice

Super Tutor was built *for* this format, not adapted to it.

---

*This comparison is based on publicly available information about competing products as of 2024. Features may change.*