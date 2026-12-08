# Vision Discord bot

Vision is a standalone Linux Discord bot for recovery information, mental-health information and user-chosen recovery tools. It uses outbound HTTPS and the Discord Gateway. It opens no listening port and has no Netlify dependency.

The tool catalog contains the 64 teaching-card tools from `Recovery_Meeting_Mega_Tool_Guide (1).docx`. The problem-to-tool index and facilitator lesson-selection instructions were excluded. Descriptions, cautions and original source links were imported as reference data. Exercise prompts were independently written. They are not reproductions of official worksheets.

## Commands

| Command | Behavior |
| --- | --- |
| `/vision-help` | Commands, privacy information and configured request limits |
| `/faq` | Browse saved answers in pages; choose a question to read its answer |
| `/steps program:` | Official program steps source; unsupported frameworks are explained |
| `/traditions program:` | Official program traditions source |
| `/just-for-today program:` | Official daily reading link, or researched availability lookup |
| `/tools` | Browse the skills and tools library by name; choose an entry to read its explanation |
| `/tool` | Explain a library entry, with its approach's description and qualities, and start its exercise |
| `/exercise` | Step-by-step walkthrough of any skill or tool. Answer (type a response, shown back to you), Begin, Next/Skip, Back, Clarify (saved help or a typed question), My answers, Pause, Resume and Stop |
| `/ask` | Cited recovery-program, mental-health and treatment information. The reply shows your question first, labeled **Question**, then the answer, labeled **Answer** |
| `/side-effects medicine: country:` | Current sourced common effects and serious warning information |
| `/interactions medicines: country:` | Limited sourced interaction lookup for entered medicines/products |
| `/skills approach:` | Browse the library by approach, with a factual description of the approach |
| `/skill name:` | Explain a library entry, with its approach's description and qualities; researched lookup for a skill outside the library |
| `/find problem:` | Describe what you are struggling with and find matching skills and exercises |
| `/approach` | Browse the 17 therapy approaches; choose one to read what it is and see its skills and tools |
| `/medication` | Information about approved uses, common off-label uses, evidence, side effects and warnings, with country supplied |
| `/worksheet` | Search the worksheet library by name, topic or discipline; choose one to read about it |
| `/fill` | Fill out an interactive worksheet here in Discord, one question at a time |
| `/resources` | Search by city/region and country, prioritizing non-police crisis and peer services |

Replies are ephemeral Discord messages. All 255 steps provide a plain-language explanation followed by a neutral question.

**Typed answers.** The Answer button opens a Discord form (up to 1,000 characters per step). On the intro screen it asks, optionally, what the person wants to work on; that stays at the top of every step. Each answer is shown back in the exercise message, earlier answers appear underneath, and My answers, finishing, or Stop show everything written in full. This is so people can keep track of what they entered, including people who are tired, distressed or not sober. A blank submission clears that answer. Answers are held only in memory inside that one exercise's controls: never written to disk, logged, interpreted or sent to OpenAI. The bot drops them when the exercise stops, finishes, the controls expire or the bot restarts; the private message keeps showing the text until the person dismisses it or Discord clears it. Typed answers are checked locally with the same early crisis-language check as questions, and a match shows the safety message.

**Clarify.** Clarify opens a form with an optional question box. Left blank, it shows the saved step-specific explanation with no AI call. With a question typed in, it shows the saved explanation and also sends the question, with the tool name and the step's own wording, through the normal sourced `/ask` flow (topic check, citations, daily limits). The participant's exercise answers are never included.

Controls expire after 60 minutes of inactivity. After a restart, users can start a new exercise.

Common questions are answered directly from 49 source-checked FAQs and the 64 tool definitions, without OpenAI calls or daily AI allowance. `/faq` lists available questions; `/ask` also recognizes them. Matching uses complete questions and explicit aliases, so added personal context goes through the normal researched flow. FAQ entries include sources and review dates and expire after 90 days until reviewed again. These are source checks, not clinical approval. Personal questions and model-generated answers are never cached.

Other information questions call OpenAI Responses with web search. The default model is `gpt-6-luna`, with low reasoning effort. No paid fallback model is configured. The model can be changed through `OPENAI_MODEL`.

Medication instructions distinguish approved and off-label uses and require an appropriate source for the latter. The policy excludes personal diagnosis, medication selection, dosing, tapering and recommendations to change treatment. Emergency support covers possible suicide, self-harm, overdose, severe reactions, dangerous withdrawal and imminent harm. An early keyword check supplements the model's safety instructions. It is not a reliable clinical risk assessment or a monitoring service.

Resource searches request current coverage, hours, eligibility and police-involvement policies from first-party sources. Unknown policies must be labeled unknown. Medication answers use the clinical/skills source domains listed in `recovery_bot/policy.py`. Other informational answers can also cite official recovery-program domains. Resource searches allow broader domains to find local community providers. Citation validation confirms that links were returned by the search tool. It does not prove that every claim is accurate or that a provider's policy is unchanged.

## The skills and tools library

Skills and tools are one library, not two concepts: the 64 entries in `data/tools.json` are browsable through both `/tools` (by name) and `/skills` (by approach). Either command shows a paged list with a dropdown; choosing an entry opens its explanation in a separate private reply and keeps the list available. Every explanation gives the entry's description, a factual description of each approach it belongs to with that approach's qualities, its cautions and its original resource. Approach facts live in `data/approaches.json` and are drawn from the source-checked saved FAQ answers on the schools of therapy. Every explanation also has a **Start exercise** button, so any skill or tool can be walked through step by step. `/tool` and `/skill` explain one entry directly with the same card and button. `/exercise` accepts any library entry; a name that matches several entries opens the same picker instead of an error. Approach links are discovery aids, not claims that a program owns a technique. A standalone skill is not a complete therapy program.

## Finding help for a specific problem

`/find` matches a description of what someone is struggling with — urges, anxiety, low mood, self-esteem, sleep, and eleven more — to library entries that can help. Matching is keyword-based and local, using the problem list in `data/problems.json` and the problem tags on each tool: no AI call, and no question text is stored. A description that matches a problem opens that problem's entries in the library browser, where any entry can be read and started as an exercise. For example, describing a craving leads to the urge tools, including urge surfing, and the guided walkthrough with practical next steps — not just a definition. If the description matches more than one problem, the others are named as related. If nothing matches, Vision offers a list of problems to choose from. Crisis language gets the safety message instead of a match.

## Therapy approaches

`/approach` browses the 17 approaches in `data/approaches.json` — CBT, REBT, DBT, ACT, SMART, MI, SFBT, General, IFS, CPT, PE, Schema, MBCT, IPT, CFT, somatic and CM. Choosing one shows its factual description, qualities and sources, drawn from the source-checked saved FAQ answers. A **Browse its tools** button opens that approach's skills and tools in the library browser, where each entry can be read and started as an exercise. Naming an approach (`/approach IFS`, or a partial name like `cognitive`) jumps straight to it, or to a short list when several match. Nine approaches — IFS, CPT, PE, Schema, MBCT, IPT, CFT, somatic and CM — have no library entries tagged to them yet, so their button says so honestly instead of showing an empty list; the explanation and the `/faq` answer are still there. No AI call is used.

## Worksheet library

`/worksheet` searches a saved library of 36 worksheets in `data/worksheets.json` — no AI call, no allowance used. Search by name or topic (triggers, cravings, relapse prevention, coping strategies, cognitive distortions, values, motivation, boundaries, recovery planning and more) and filter by discipline: SMART, CBT, DBT, ACT, SFBT, 12-step or General. Results open in the same clickable browser as the skills library: choosing a worksheet shows what it is for, its discipline and topics, its access requirements, its source link and the library tools it relates to. Every source link was checked to return successfully when the library was built. When a worksheet has exactly one related tool, its explanation carries a **Start exercise** button for that tool's walkthrough. If the library has no match, Vision offers a **Search the web** button that runs the previous sourced lookup instead (uses AI allowance). REBT and MI worksheets live under SMART in this library, since SMART draws on REBT and CBT.

## Interactive worksheets

Every worksheet in the library can be filled out inside Discord, one question at a time, with no AI call and no allowance used. Their questions live in `data/worksheet_forms.json` — 36 forms, 142 questions — and adding another is a data-only change: add its questions there and it appears in `/fill` autocomplete and in `/worksheet` automatically. In `/worksheet` every entry is marked ✎; choosing one shows a **Fill out in Discord** button, and `/fill` starts one directly by name or ID. (Discord caps autocomplete at 25, so typing a few letters filters the rest.) For the index pages and longer workbooks — the SMART Toolbox, the DBT Skills List, the ACT worksheets, the Twelve Steps and the CCI workbooks — the form is a short guided version that helps pick a tool or work through the key questions, and says so in its introduction. Each question has Answer, Skip, Back, My answers, Pause and Stop, like the guided exercises. At the end, **Send me a copy** sends the finished worksheet to the participant's DMs (if DMs are closed it says so and the answers stay in the private message). Answers are kept in memory only while the worksheet is open, shown back in the private message, and never saved or sent to OpenAI.

## Recovery programs

Use `/ask` for questions about 12-step fellowships and secular, spiritual or faith-based recovery programs. Coverage includes steps, traditions, sponsorship, meeting formats, program terminology, literature, participation and requested factual comparisons. Official starting points are kept in `data/programs.json`.

| Program | Official source |
| --- | --- |
| Alcoholics Anonymous | https://www.aa.org/ |
| Narcotics Anonymous | https://na.org/ |
| Sex and Love Addicts Anonymous or SLAA | https://slaafws.org/ |
| Women for Sobriety or WFS | https://www.womenforsobriety.org/ |
| Celebrate Recovery | https://celebraterecovery.com/ |
| Recovery Dharma | https://recoverydharma.org/ |

Women for Sobriety describes its meetings as secular. Vision attributes each program's stated beliefs and practices to its official sources and explains local variation when verified. Its instructions require neutral comparisons, respect for participant beliefs and sexual identities, and verification of meeting information. Fellowship literature is a source for program descriptions, not clinical claims about medication safety or effectiveness. Program pages are therefore excluded from the medication command's source filter and citation validation.

The 64-tool exercise catalog retains its existing scope. Basic program definitions can use the saved FAQs. Other recovery-program questions use the sourced information flow and existing topic checks and limits.

## SMART Recovery, psychology and recovery history

SMART Recovery coverage includes the four points, CBT/REBT foundations, motivation, urges, balanced living, meetings, facilitation, Family & Friends, and official tools. Current operational details use fresh source checks. Psychology coverage includes research disciplines, professional specialties, historical schools and therapy modalities, with these categories kept distinct. APA sources supplement existing clinical sources.

Rational Recovery is covered in historical context when asked or relevant, including SMART's origins and AVRT terminology. Historical claims must be sourced and attributed. Vision must not equate it with current SMART, infer active services from old pages, or treat historical claims as medical evidence. Saved introductory answers supplement the live sourced flow.

## Schools of therapy in the FAQ

`/faq` has a grouped block of saved, source-checked answers on schools of therapy: an overview of the main families (APA), CBT, REBT, DBT, ACT, a comparison of CBT/REBT/DBT/ACT, motivational interviewing, solution-focused brief therapy, behavior therapy, exposure therapy, psychodynamic therapy and psychoanalysis, humanistic therapy (person-centered, Gestalt, existential), family/systemic therapy and EMDR. Sources are the approach's own professional body where one was available (Albert Ellis Institute, Behavioral Tech, ACBS, MINT, BACP, AFT, EMDRIA) plus APA, NIMH and Cleveland Clinic. Answers describe approaches without ranking them or recommending one to a person. Where evidence ratings are disputed (EMDR), both the guideline and the published critique are cited. Other approaches, such as interpersonal therapy or schema therapy, still go through the researched `/ask` flow.

## Usage and privacy

- The default limits are 100 AI questions per UTC day for the bot and 20 per person. The shared bot limit takes precedence, so these defaults allow 100 total daily questions across all users. Each question reserves one slot atomically in SQLite before topic classification. Failures use a slot and do not trigger automatic retries. Increase the shared limit explicitly if you want a larger overall allowance.
- Questions without a saved answer first make a short, search-free topic-classification call using Luna. Relevant questions then make a separate sourced-answer call. Off-topic or unclear questions do not perform a web search. Each sourced-answer call permits at most two web-search tool calls and 1,800 output tokens. Web search incurs its own API charges in addition to model tokens. Request caps are not a guaranteed dollar spending limit or an account-wide billing cap.
- Setting either request limit to zero disables paid answers. The library, exercises and saved Clarify text continue to work.
- The SQLite file stores dates, counts, off-topic event/cooldown timestamps and keyed hashes of Discord user IDs. It stores no questions, answers, names or exercise content. Records older than seven days are removed when the next request is reserved. Preserve this file when migrating to retain counters.
- Saved answers, tool browsing and exercise answers are not sent to OpenAI. A question typed into an exercise's Clarify box is sent, like `/ask`. Paid lookup questions are sent to OpenAI and may produce web-search queries. `store=false` is set, but this does not override the provider's abuse-monitoring or retention policies. Discord also processes interactions and private replies. Omit identifying details from questions.
- Only slash commands and their buttons are handled. The bot does not read ordinary server chat. It does not contact moderators, clinicians or emergency services on a user's behalf.

## Topic scope and repeated off-topic requests

Vision checks the actual requested task before searching or answering. Its scope covers recovery, mental health, medications, treatments, tools, worksheets, related resources and questions about Vision. Relevant personal struggles and practical barriers to recovery are within scope. Personal diagnosis or dose-change questions receive the existing safety boundary rather than an off-topic strike. Unclear questions ask for context without adding a strike.

Clearly unrelated questions receive a fixed refusal. The default is three off-topic questions in a rolling ten-minute window, followed by a 30-minute cooldown on that person's AI questions. During a cooldown the bot rejects further AI requests before contacting OpenAI. Other users retain their own access. Tool browsing and guided exercises remain available. The existing early emergency-response path runs before limits. The model-based classifier can also route possible emergencies to the basic safety response when a request is admitted.

The threshold, window and cooldown are configurable with `OFF_TOPIC_THRESHOLD`, `OFF_TOPIC_WINDOW_MINUTES` and `OFF_TOPIC_COOLDOWN_MINUTES`. Restarting the bot preserves the cooldown. Expired strikes stop counting, and uncertain classifications or classifier failures do not add strikes. The SQLite tables are added automatically to existing usage databases without resetting counts.

Classification is model-based and can be wrong. These tests verify enforcement using mocked route decisions. Live relevance, adversarial and clinical-safety evaluation remains part of private acceptance testing.

Existing installations retain limits explicitly set in their environment file. To use these limits, set `AI_REQUESTS_PER_DAY=100` and `AI_REQUESTS_PER_USER_PER_DAY=20` in `/etc/vision.env`, then restart the service with `sudo systemctl restart vision`. Existing usage counts and off-topic cooldowns are preserved.

## Linux installation

Use Python 3.11 or newer and a Linux host with outbound HTTPS and WebSocket connectivity. Run one service instance per usage database. The application supports atomic SQLite reservations, but SQLite files should live on local disk rather than network storage.

Set the Discord application and bot display name to Vision in the Developer Portal. Create a dedicated Discord application in the Discord Developer Portal. Add its bot to the intended server with the `bot` and `applications.commands` OAuth scopes and basic message/embed permissions. Administrator permission and privileged Message Content intent are unnecessary. This Gateway implementation does not use an Interactions Endpoint URL. Keep that setting empty for this application.

For a fresh Debian/Ubuntu server, run the following commands on the Linux server. Git downloads the contents of the `justinward108/vision` repository and creates `/opt/vision`; that directory does not need to exist first. This means the Vision repository, not the Poor Camp workspace or your Downloads directory.

```sh
sudo apt update
sudo apt install -y git python3 python3-venv
sudo git clone https://github.com/justinward108/vision.git /opt/vision
```

Install the environment and run the mocked tests:

```sh
cd /opt/vision
sudo python3 -m venv .venv
sudo .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

Create the configuration file from the repository's example:

```sh
sudo cp /opt/vision/.env.example /etc/vision.env
sudo chmod 600 /etc/vision.env
sudo nano /etc/vision.env
```

In that file, fill in the bot token and the API key approved for this bot, and restrict access to the file. `DISCORD_GUILD_ID` is optional. Setting it registers commands only in that development server for fast testing. Without it, commands register globally and may take time to appear. Use a dedicated bot application to avoid replacing another application's command set.

Install the service under a dedicated account using administrative access.

```sh
sudo useradd --system --home /var/lib/vision --shell /usr/sbin/nologin vision
sudo chown root:root /etc/vision.env
sudo chmod 600 /etc/vision.env
sudo cp deploy/vision.service /etc/systemd/system/vision.service
sudo systemctl daemon-reload
sudo systemctl enable --now vision
sudo systemctl status vision
```

The service creates `/var/lib/vision` and restricts filesystem writes to it. Configuration is read from the environment. No key was copied from another project, and no live API or Discord call was made during implementation.

## Validation and launch status

One hundred and sixteen local automated tests pass using mocked OpenAI and Discord interactions. They cover all 64 tools, the unified library browser, approach facts and exercise start buttons, the `/approach` browser, the problem finder, the worksheet library, interactive worksheet forms and DM export, saved-answer matching and expiry, zero-call/quota behavior, private FAQ replies, lookup by name/ID, neutral prompt content, citation provenance, URL restrictions, quota persistence, concurrent quota reservations, UTC rollover, user-bound controls, duplicate button behavior, emergency routing and the normal command registration path. Dependencies were checked with discord.py 2.7.1 and aiohttp 3.14.5 on Python 3.15.1 in the available Windows environment.

Linux service startup, Discord server installation, model access and live clinical-answer quality still need acceptance testing. Before a public launch, review a sample of medication, off-label, resource, adversarial and crisis answers with a qualified reviewer and test in a private Discord server. Actual source content, clinical accuracy and local service availability cannot be established by mocked responses.

Exercise prompts for behavioral experiments, TIPP, paced breathing and progressive muscle relaxation use source-review and safety questions instead of directing exposure or physical procedures. The remaining prompts ask users for their own entries. The original worksheet governs its own fields and instructions. SMART Five Questions now uses direct, independently paraphrased questions and a review step. DEAR MAN separates its components into eight steps. ABC and thought-record fields define the terms before asking for a personal entry. No filled-in example or replacement thought is supplied.

## Implementation references

- [OpenAI GPT-6 Luna model](https://developers.openai.com/api/docs/models/gpt-6-luna)
- [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search)
- [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
- [Discord Gateway](https://discord.com/developers/docs/events/gateway)
- [discord.py interactions](https://discordpy.readthedocs.io/en/stable/interactions/api.html)
- [SMART Recovery toolbox](https://smartrecovery.org/toolbox)

The guide's links are preserved in `data/tools.json`. Some are general resource pages. A complete live link audit has not been performed. `/worksheet` performs a fresh sourced lookup when called.

## Fellowship literature commands

Program autocomplete now includes AA, NA, SLAA, Al-Anon/Alateen, ACA/ACoA, CoDA, OA, Gamblers Anonymous and Crystal Meth Anonymous alongside the existing non-Twelve-Step programs. `/ask` handles specific fellowship questions. `/steps` and `/traditions` return verified official literature links, not a generic AA text substituted for every program. Where no direct resource is cataloged, the normal paid sourced lookup searches for it. Non-Twelve-Step entries explain that their own framework differs.

`/just-for-today` links directly to AA Daily Reflections, NA daily meditations (Just for Today and A Spiritual Principle A Day), and ACA's daily meditation. Other selections use a sourced availability search and must report when no official reading can be verified. No full copyrighted readings are copied. Direct links do not fetch the reading or assert today's text/date. The publisher controls its page's date and timezone. Researched fallbacks use the existing AI allowance. Every reply remains ephemeral. `/faq` browses twelve saved questions at a time with private Previous/Next buttons and a question dropdown. Selecting a question opens its saved answer in a separate private reply and keeps the browser available. Buttons expire after 15 minutes; rerun `/faq` to reopen. The optional `page` argument still works.

## SMART Recovery Family & Friends

`/ask` explicitly covers SMART Family & Friends, its CRAFT foundations and its official participant tools. Five saved FAQs explain the program, CRAFT, tool examples, worksheets and walkthrough access without paid calls. The official Family & Friends worksheet index is a source reference for questions about communication, self-care, boundaries, change planning, ambivalence and trust. Current researched explanations must verify tool fields and avoid inventing acronym expansions, personal answers or conversation scripts. This adds informational coverage; the 64-tool `/exercise` menu is unchanged. Family & Friends is distinct from the main 4-Point program, Al-Anon and professional CRAFT treatment.

## Therapeutic approaches and medication lookups

The primary meaning of psychology approaches here is CBT, REBT, DBT, ACT, Internal Family Systems (IFS), CPT, Prolonged Exposure (PE), EMDR, Schema Therapy, MBCT/MBSR, Interpersonal Psychotherapy (IPT), Compassion-Focused Therapy (CFT), somatic approaches, Contingency Management and related therapeutic methods, rather than academic psychology subfields. The existing 64 skills now carry approach associations and search aliases. `/skills approach:REBT` includes ABC, disputing beliefs and self-acceptance associations; `/skills approach:General` includes Play the tape through and other nonexclusive coping practices. See the skills and tools library section above for how entries, approach facts and exercises fit together. A user-selected skill outside the saved library can be explained using `/skill` through the paid sourced lookup; it is not automatically added as a local guided exercise.

`/side-effects` accepts a medicine, country and optional formulation. `/interactions` accepts the medicine/product list and country, asks the answer system to identify active ingredients, clarify ambiguity and require at least two products. Both use the medication source filter, quota and emergency routing. Interactions are a limited web-researched information lookup, not a validated exhaustive interaction database. The response must distinguish documented risks and unverified pairs and must not call a combination safe because no interaction was found. It directs complete-list review to a pharmacist/prescriber without recommending drug/dose changes or timing workarounds. OTC products, supplements and alcohol can be included. Live clinical-answer acceptance testing remains pending.
