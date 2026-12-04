# Vision Discord bot

Vision is a standalone Linux Discord bot for recovery information, mental-health information and user-chosen recovery tools. It uses outbound HTTPS and the Discord Gateway. It opens no listening port and has no Netlify dependency.

The tool catalog contains the 64 teaching-card tools from `Recovery_Meeting_Mega_Tool_Guide (1).docx`. The problem-to-tool index and facilitator lesson-selection instructions were excluded. Descriptions, cautions and original source links were imported as reference data. Exercise prompts were independently written. They are not reproductions of official worksheets.

## Commands

| Command | Behavior |
| --- | --- |
| `/vision-help` | Commands, privacy information and configured request limits |
| `/tools` | Browse by name or ID, with pagination |
| `/tool` | Explain a selected tool and show its original resource |
| `/exercise` | Optional neutral prompts with Begin, Next or skip, Back, Clarify, Pause, Resume and Stop |
| `/ask` | Cited recovery, mental-health and treatment information |
| `/medication` | Information about approved uses, common off-label uses, evidence, side effects and warnings, with country supplied |
| `/worksheet` | Search for the original worksheet or resource and check download/access requirements |
| `/resources` | Search by city/region and country, prioritizing non-police crisis and peer services |

Replies are ephemeral Discord messages. Exercises use the participant's own private notes. The application does not accept, interpret, complete or store worksheet answers. Controls expire after 15 minutes of inactivity. After a restart, users can start a new exercise.

Information commands call OpenAI Responses with web search. The default model is `gpt-6-luna`, with low reasoning effort. No paid fallback model is configured. The model can be changed through `OPENAI_MODEL`.

Medication instructions distinguish approved and off-label uses and require an appropriate source for the latter. The policy excludes personal diagnosis, medication selection, dosing, tapering and recommendations to change treatment. Emergency support covers possible suicide, self-harm, overdose, severe reactions, dangerous withdrawal and imminent harm. An early keyword check supplements the model's safety instructions. It is not a reliable clinical risk assessment or a monitoring service.

Resource searches request current coverage, hours, eligibility and police-involvement policies from first-party sources. Unknown policies must be labeled unknown. Health answers are restricted to the source domains listed in `recovery_bot/policy.py`. Resource searches allow broader domains to find local community providers. Citation validation confirms that links were returned by the search tool. It does not prove that every claim is accurate or that a provider's policy is unchanged.

## Usage and privacy

- The default limits are 20 AI requests per UTC day for the bot and five per person. Each attempted API request reserves a slot atomically in SQLite before submission. Failures use a slot and do not trigger automatic retries.
- Each request permits at most two web-search tool calls and 1,800 output tokens. Web search incurs its own API charges in addition to model tokens. Request caps are not a guaranteed dollar spending limit or an account-wide billing cap.
- Setting either request limit to zero disables paid answers. The library and exercises continue to work.
- The SQLite file stores dates, counts and keyed hashes of Discord user IDs. It stores no questions, answers, names or exercise content. Records older than seven days are removed when the next request is reserved. Preserve this file when migrating to retain counters.
- User questions are sent to OpenAI and may produce web-search queries. `store=false` is set, but this does not override the provider's abuse-monitoring or retention policies. Discord also processes interactions and private replies. Omit identifying details from questions.
- Only slash commands and their buttons are handled. The bot does not read ordinary server chat. It does not contact moderators, clinicians or emergency services on a user's behalf.

## Linux installation

Use Python 3.11 or newer and a Linux host with outbound HTTPS and WebSocket connectivity. Run one service instance per usage database. The application supports atomic SQLite reservations, but SQLite files should live on local disk rather than network storage.

Set the Discord application and bot display name to Vision in the Developer Portal. Create a dedicated Discord application in the Discord Developer Portal. Add its bot to the intended server with the `bot` and `applications.commands` OAuth scopes and basic message/embed permissions. Administrator permission and privileged Message Content intent are unnecessary. This Gateway implementation does not use an Interactions Endpoint URL. Keep that setting empty for this application.

Copy this directory to `/opt/vision` on the Linux host. Then install the environment and test it.

```sh
cd /opt/vision
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

Copy `.env.example` to `/etc/vision.env`, fill in the bot token and the API key approved for this bot, and restrict access to the file. `DISCORD_GUILD_ID` is optional. Setting it registers commands only in that development server for fast testing. Without it, commands register globally and may take time to appear. Use a dedicated bot application to avoid replacing another application's command set.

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

Nineteen local automated tests pass using mocked OpenAI and Discord interactions. They cover all 64 tools, lookup by name/ID, neutral prompt content, citation provenance, URL restrictions, quota persistence, concurrent quota reservations, UTC rollover, user-bound controls, duplicate button behavior, emergency routing and the normal command registration path. Dependencies were checked with discord.py 2.7.1 and aiohttp 3.14.5 on Python 3.15.1 in the available Windows environment.

Linux service startup, Discord server installation, model access and live clinical-answer quality still need acceptance testing. Before a public launch, review a sample of medication, off-label, resource, adversarial and crisis answers with a qualified reviewer and test in a private Discord server. Actual source content, clinical accuracy and local service availability cannot be established by mocked responses.

Exercise prompts for behavioral experiments, TIPP, paced breathing and progressive muscle relaxation use source-review and safety questions instead of directing exposure or physical procedures. The remaining prompts ask users for their own entries. The original worksheet governs its own fields and instructions.

## Implementation references

- [OpenAI GPT-6 Luna model](https://developers.openai.com/api/docs/models/gpt-6-luna)
- [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search)
- [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
- [Discord Gateway](https://discord.com/developers/docs/events/gateway)
- [discord.py interactions](https://discordpy.readthedocs.io/en/stable/interactions/api.html)
- [SMART Recovery toolbox](https://smartrecovery.org/toolbox)

The guide's links are preserved in `data/tools.json`. Some are general resource pages. A complete live link audit has not been performed. `/worksheet` performs a fresh sourced lookup when called.
