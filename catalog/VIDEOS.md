# Video catalog

One entry per video: what it covers, where it lives, what it links to. Written by `yt youtube`
(youtube-meta.py build) between each video's markers; `yt published NAME URL` fills in the link and date.

<!-- video:agentcli -->
### HubSpot Is Going Headless: Stop Burning Credits on Repeat Agent Tasks

- **Slug:** `agentcli` · **Channel:** HubSpot Developers · **Series:** HubSpot Is Going Headless
- **Status:** published
- **YouTube:** https://youtu.be/AzR_jCgFKh8
- **Published:** 2026-12-01
- **Length:** 06:44
- **Summary:** Shows why repeat agent runs burn credits, then sets up the HubSpot Agent CLI: clone Hannah's exercise, install the CLI, log in, install skills and create a service key. An agent then finds stale deals, shows a dry run, creates follow-up tasks and saves the work as a script, which is changed to 7 days and rerun without the agent.
- **Audience:** HubSpot admins, RevOps and builders who already use AI agents and want repeatable CRM tasks without paying for an agent round trip every run
- **Topics:** HubSpot Agent CLI, service key, scopes, stale deals, follow-up tasks, dry run, saved scripts, headless HubSpot
- **Questions it answers:** How do I install the HubSpot Agent CLI and log in? · How do I create a HubSpot service key and choose its scopes? · How do I find stale deals in HubSpot with an AI agent and the CLI? · Can an agent create HubSpot follow-up tasks with a dry run first? · How do I save an agent's work as a script I can rerun without the agent?
- **Chapters:** 00:00 Why use the HubSpot Agent CLI instead of repeat agent runs · 00:27 Clone the HubSpot Agent CLI exercise in VS Code · 01:06 Install the HubSpot Agent CLI and restart the shell · 01:32 Log in to HubSpot from the CLI and approve scopes · 02:32 Install agent skills for the HubSpot Agent CLI · 03:03 Create a HubSpot service key with deals, contacts and owners scopes · 03:53 Seed example deals in HubSpot with the exercise script · 04:17 Find stale deals and create follow-up tasks with a dry run · 05:23 Check the new HubSpot tasks and the saved script · 05:39 Change the stale-deal window from 14 to 7 days · 05:59 Rerun the saved script without the agent
- **Links used:** [Create a free HubSpot developer account](https://app.hubspot.com/signup-hubspot/developers), [HubSpot Agent CLI guide](https://developers.hubspot.com/docs/developer-tooling/local-development/agent-cli/guide), [HubSpot Agent CLI public beta announcement](https://developers.hubspot.com/changelog/hubspot-agent-cli-available-in-public-beta), [HubSpot MCP server: connect your AI tools](https://developers.hubspot.com/ai-tools/mcp), [Join the HubSpot builder and developer community](https://developers.hubspot.com/community), [Read the walkthrough: HubSpot's CRM is going headless (blog)](https://developers.hubspot.com/blog/hubspots-crm-is-going-headless-now-choose-your-own-adventure), [Subscribe to HubSpot Developers](https://www.youtube.com/@HubSpotDevelopers?sub_confirmation=1), [Try the exercise yourself (GitHub)](https://github.com/hubspotdev/builder-exercises/tree/main)
- **Related:** final-agents-2-full-4k (the previous video: stale deals with Claude)
<!-- /video:agentcli -->

<!-- video:final-agents-2-full-4k -->
### HubSpot Is Going Headless: Run Your CRM From Claude

- **Slug:** `final-agents-2-full-4k` · **Channel:** HubSpot Developers · **Series:** HubSpot Is Going Headless
- **Status:** published
- **YouTube:** https://youtu.be/NYf49WmdGAI
- **Published:** 2026-12-01
- **Length:** 04:26
- **Summary:** Connects Claude to HubSpot with the HubSpot connector, choosing scopes, and has an agent create three example deals, find the stale ones and add follow-up tasks, then schedules the stale-deal check as a daily Claude task. Uses an exercise by a colleague builder advocate.
- **Audience:** HubSpot admins, RevOps and builders who already use Claude and want agents to do routine CRM work
- **Topics:** HubSpot connector for Claude, HubSpot MCP server, connector scopes, deals, stale deals, tasks, scheduled tasks in Claude, headless HubSpot
- **Questions it answers:** How do I connect Claude to HubSpot? · Which scopes should the HubSpot connector get? · Can Claude create deals in HubSpot? · How do I find stale deals in HubSpot with an AI agent? · Can I schedule a recurring HubSpot task in Claude?
- **Chapters:** 00:00 HubSpot is going headless: agents in Claude · 00:26 Connect Claude to HubSpot with the connector · 01:00 Choose the connector's scopes · 01:33 Create HubSpot deals from a Claude prompt · 02:21 Find stale deals and add follow-up tasks · 03:25 Schedule the stale-deal check in Claude · 04:00 Next: the HubSpot Agent CLI
- **Links used:** [Create a free HubSpot developer account](https://app.hubspot.com/signup-hubspot/developers), [Get the HubSpot connector for Claude](https://www.hubspot.com/claude/connector), [How the HubSpot MCP server works (docs)](https://developers.hubspot.com/docs/build-with-ai/remote-mcp-server), [HubSpot Agent CLI guide](https://developers.hubspot.com/docs/developer-tooling/local-development/agent-cli/guide), [HubSpot MCP server: connect your AI tools](https://developers.hubspot.com/ai-tools/mcp), [Install the HubSpot connector in Claude](https://claude.ai/directory/connectors/hubspot), [Join the HubSpot builder and developer community](https://developers.hubspot.com/community), [Read the walkthrough: HubSpot's CRM is going headless (blog)](https://developers.hubspot.com/blog/hubspots-crm-is-going-headless-now-choose-your-own-adventure), [Subscribe to HubSpot Developers](https://www.youtube.com/@HubSpotDevelopers?sub_confirmation=1), [Try the exercise yourself (GitHub)](https://github.com/hubspotdev/builder-exercises/tree/main)
- **Related:** agentcli (the next video: the HubSpot Agent CLI)
<!-- /video:final-agents-2-full-4k -->

<!-- video:whose-permissions-do-apps-use-in-hubspot -->
### HubSpot App Permissions: Whose Access Do Apps and Agents Use?

- **Slug:** `whose-permissions-do-apps-use-in-hubspot` · **Channel:** HubSpot Developers · **Series:** HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 03:25
- **Summary:** Explains whose permissions apps, AI connectors and agents use in HubSpot. User-level apps and connectors are limited to your own permissions and show your name with 'assisted by' in the audit log, while service keys and non-user apps act with their own scopes and are checked in request logs and property history.
- **Audience:** HubSpot admins, RevOps and builders who use apps, AI connectors or agents in HubSpot and want to know whose permissions they act with
- **Topics:** HubSpot app permissions, scopes, user-level apps, service keys, audit log, request logs, HubSpot connectors, HubSpot Agent CLI
- **Questions it answers:** Whose permissions does a HubSpot app use? · Can a user-level app do more than I can? · How do I see what an AI assistant changed in HubSpot? · What does a service key have access to? · Where do I find the API calls an app or service key made?
- **Chapters:** 00:00 Whose permissions does a HubSpot app use? · 00:14 User-level apps can't exceed your HubSpot permissions · 00:52 Find an assisted-by app in the HubSpot audit log · 01:05 HubSpot connectors for Claude, ChatGPT, Gemini and Copilot · 01:40 Service keys: permissions independent of any user · 01:52 Apps that act on their own for the whole account · 02:11 See API calls in service key and app request logs · 02:24 HubSpot Agent CLI: sign in as you or use a service key · 02:49 Recap: whose permissions is it using?
- **Links used:** [Create a free HubSpot developer account](https://app.hubspot.com/signup-hubspot/developers), [How user-level access works for apps (docs)](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/user-level-apps), [HubSpot AI connectors (Claude, ChatGPT, Copilot, Gemini)](https://www.hubspot.com/ai-tools), [HubSpot Agent CLI guide](https://developers.hubspot.com/docs/developer-tooling/local-development/agent-cli/guide), [HubSpot MCP server: connect your AI tools](https://developers.hubspot.com/ai-tools/mcp), [HubSpot app scopes (docs)](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/scopes), [HubSpot connector for Claude](https://www.hubspot.com/claude/connector), [Join the HubSpot builder and developer community](https://developers.hubspot.com/community), [Make API requests with a service key (docs)](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/authentication/account-service-keys), [Read the walkthrough: HubSpot's CRM is going headless (blog)](https://developers.hubspot.com/blog/hubspots-crm-is-going-headless-now-choose-your-own-adventure), [Subscribe to HubSpot Developers](https://www.youtube.com/@HubSpotDevelopers?sub_confirmation=1)
- **Related:** final-agents-2-full-4k, agentcli
<!-- /video:whose-permissions-do-apps-use-in-hubspot -->

<!-- video:caitlin-3day-crm -->
### HubSpot Is Going Headless: Build Your CRM by Asking Claude

- **Slug:** `caitlin-3day-crm` · **Channel:** HubSpot Developers · **Series:** HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 04:17
- **Summary:** Walks through Caitlin Siegrist's three-day guide to a working HubSpot CRM using Claude. Day 1 connects the HubSpot connector with write approvals on and creates contacts, Day 2 builds a deal pipeline, a property and a lead form, and Day 3 has Claude create follow-up tasks. Ends on what the connector can't do.
- **Audience:** Solo owners, small-team founders and first-time CRM builders who keep leads in a spreadsheet and want a working HubSpot CRM without learning every setting
- **Topics:** set up a HubSpot CRM, HubSpot connector for Claude, Needs approval, deal pipeline, custom property, lead capture form, follow-up tasks, headless HubSpot
- **Questions it answers:** How do I connect Claude to HubSpot? · Can Claude create HubSpot contacts from a prompt? · How do I set up a deal pipeline in HubSpot with Claude? · How do I create HubSpot follow-up tasks on a free account? · What can't the HubSpot connector for Claude do?
- **Chapters:** 00:00 Set up a HubSpot CRM with Claude in 3 days · 00:43 What you need: a free HubSpot account and a paid Claude plan · 00:58 Day 1: Connect Claude to HubSpot and turn on approvals · 01:26 Create HubSpot contacts from a Claude prompt · 02:00 Day 2: Build a HubSpot deal pipeline with Claude · 02:34 Add a custom property and a lead capture form · 02:58 Day 3: Create HubSpot follow-up tasks with Claude · 03:29 What the HubSpot connector can't do · 03:43 Recap and a thanks to Caitlin Siegrist
- **Links used:** [Create a free HubSpot developer account](https://app.hubspot.com/signup-hubspot/developers), [Get the HubSpot connector for Claude](https://www.hubspot.com/claude/connector), [Get the free HubSpot CRM](https://www.hubspot.com/products/crm), [HubSpot MCP server: connect your AI tools](https://developers.hubspot.com/ai-tools/mcp), [Import records into HubSpot (docs)](https://knowledge.hubspot.com/import-and-export/import-records-for-a-single-object), [Join the HubSpot builder and developer community](https://developers.hubspot.com/community), [Read the guide: How to Set Up a Working CRM in 3 Days With HubSpot and Claude](https://developers.hubspot.com/blog/how-to-set-up-a-working-crm-in-3-days-with-hubspot-and-claude), [Read the walkthrough: HubSpot's CRM is going headless (blog)](https://developers.hubspot.com/blog/hubspots-crm-is-going-headless-now-choose-your-own-adventure), [Set up and manage pipelines in HubSpot (docs)](https://knowledge.hubspot.com/object-settings/set-up-and-customize-pipelines), [Set up and use the HubSpot connector for Claude (docs)](https://knowledge.hubspot.com/integrations/set-up-and-use-the-hubspot-connector-for-claude), [Set up pipeline automations in HubSpot (docs)](https://knowledge.hubspot.com/object-settings/set-up-pipeline-automations-for-objects), [Subscribe to HubSpot Developers](https://www.youtube.com/@HubSpotDevelopers?sub_confirmation=1)
- **Related:** final-agents-2-full-4k, agentcli
<!-- /video:caitlin-3day-crm -->

<!-- video:12-days-01-social-posts -->
### Create and Schedule HubSpot Social Posts from Claude or ChatGPT | 12 Days of HubSpot Headless

- **Slug:** `12-days-01-social-posts` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:53
- **Summary:** Create, preview, publish, and measure HubSpot social posts without leaving your AI chat.
- **Audience:** -
- **Topics:** HubSpot social media, schedule social posts with AI, HubSpot Claude connector, HubSpot ChatGPT connector, HubSpot MCP server, social media scheduling
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-01-social-posts -->

<!-- video:12-days-02-search-communications -->
### Search HubSpot Call Transcripts, Emails, and Notes with AI | 12 Days of HubSpot Headless

- **Slug:** `12-days-02-search-communications` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:35
- **Summary:** Ask your AI tool what a customer said and get the answer from your HubSpot calls, meetings, emails, and notes.
- **Audience:** -
- **Topics:** HubSpot call transcripts, search call transcripts with AI, HubSpot conversation intelligence, HubSpot Claude connector, HubSpot ChatGPT connector, HubSpot Breeze
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-02-search-communications -->

<!-- video:12-days-03-schema -->
### Create HubSpot Custom Objects, Properties, and Pipelines with AI | 12 Days of HubSpot Headless

- **Slug:** `12-days-03-schema` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:39
- **Summary:** Set up your HubSpot data model in one conversation with any AI tool that supports MCP.
- **Audience:** -
- **Topics:** HubSpot custom objects, HubSpot properties, HubSpot pipelines, HubSpot data model, HubSpot association labels, HubSpot MCP server
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-03-schema -->

<!-- video:12-days-04-reports -->
### Generate and Save Live HubSpot Reports Inside Claude | 12 Days of HubSpot Headless

- **Slug:** `12-days-04-reports` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:21
- **Summary:** Build HubSpot reports from a Claude chat that stay connected to your CRM data and update on their own.
- **Audience:** -
- **Topics:** HubSpot reports, HubSpot reporting with AI, HubSpot dashboards, Claude reports, HubSpot Claude connector, HubSpot MCP server
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-04-reports -->

<!-- video:12-days-05-import-contacts -->
### Clean Up and Import Contacts into HubSpot with Claude or ChatGPT | 12 Days of HubSpot Headless

- **Slug:** `12-days-05-import-contacts` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 03:43
- **Summary:** Hand messy contact data to Claude or ChatGPT and import it into HubSpot in one chat.
- **Audience:** -
- **Topics:** HubSpot import contacts, clean CRM data with AI, HubSpot data import, dedupe contacts, HubSpot Claude connector, HubSpot ChatGPT connector
- **Questions it answers:** 
- **Chapters:** 
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-05-import-contacts -->

<!-- video:12-days-06-audit-log -->
### Ask Claude or ChatGPT Who Changed What in Your HubSpot Account | 12 Days of HubSpot Headless

- **Slug:** `12-days-06-audit-log` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:44
- **Summary:** Get answers from your HubSpot audit log in plain language from Claude, ChatGPT, or another HubSpot MCP connector.
- **Audience:** -
- **Topics:** HubSpot audit log, HubSpot admin, HubSpot security, account activity, HubSpot Claude connector, HubSpot ChatGPT connector
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-06-audit-log -->

<!-- video:12-days-07-marketing-campaigns -->
### Plan, Launch, and Measure a HubSpot Marketing Campaign from Claude | 12 Days of HubSpot Headless

- **Slug:** `12-days-07-marketing-campaigns` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 04:23
- **Summary:** Run a full HubSpot marketing campaign from Claude: build it, launch it, measure it, and improve it.
- **Audience:** -
- **Topics:** HubSpot marketing campaigns, AI marketing campaign, HubSpot landing pages, HubSpot campaign attribution, HubSpot Claude connector, HubSpot MCP server
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-07-marketing-campaigns -->

<!-- video:12-days-08-marketing-email -->
### Create, Edit, and Analyze HubSpot Marketing Emails with AI | 12 Days of HubSpot Headless

- **Slug:** `12-days-08-marketing-email` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 04:07
- **Summary:** Draft, edit, and check the results of HubSpot marketing emails from a conversation with your AI tool.
- **Audience:** -
- **Topics:** HubSpot marketing email, AI email marketing, HubSpot email analytics, write marketing emails with AI, HubSpot Claude connector, HubSpot ChatGPT connector
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-08-marketing-email -->

<!-- video:12-days-09-buyer-intent -->
### Use HubSpot Buyer Intent Signals in Claude | 12 Days of HubSpot Headless

- **Slug:** `12-days-09-buyer-intent` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:55
- **Summary:** Bring HubSpot buyer intent signals into Claude and turn them into notes, sales angles, and target account lists.
- **Audience:** -
- **Topics:** HubSpot buyer intent, intent signals, HubSpot intent data, account-based marketing, ABM, target account list
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-09-buyer-intent -->

<!-- video:12-days-10-muse -->
### Use HubSpot from Your Desk, Car, and Smart Glasses with Muse | 12 Days of HubSpot Headless

- **Slug:** `12-days-10-muse` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 05:55
- **Summary:** See the HubSpot connector for Meta’s Muse at work in three places: your computer, your car, and your smart glasses.
- **Audience:** -
- **Topics:** HubSpot Muse connector, Meta Muse, HubSpot mobile, HubSpot CarPlay, smart glasses AI, voice AI CRM
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-10-muse -->

<!-- video:12-days-11-chatgpt-ads -->
### Create a ChatGPT Ad Campaign with HubSpot from One Chat | 12 Days of HubSpot Headless

- **Slug:** `12-days-11-chatgpt-ads` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:02
- **Summary:** Build and launch a ChatGPT ad campaign with HubSpot, including the landing page, form, files, and creative, from a single chat.
- **Audience:** -
- **Topics:** ChatGPT ads, advertise on ChatGPT, HubSpot ads, AI search advertising, HubSpot landing page, lead generation
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-11-chatgpt-ads -->

<!-- video:12-days-12-sequences -->
### Build HubSpot Sequences and Enroll Contacts from Claude | 12 Days of HubSpot Headless

- **Slug:** `12-days-12-sequences` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 05:51
- **Summary:** Set up and launch a HubSpot sequence from Claude, from sales templates to enrolled contacts, in one chat.
- **Audience:** -
- **Topics:** HubSpot sequences, sales sequences with AI, HubSpot sales templates, sales outreach automation, enroll contacts, HubSpot Claude connector
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-12-sequences -->

<!-- video:12-days-13-workflows -->
### Build and Edit HubSpot Workflows from Claude | 12 Days of HubSpot Headless

- **Slug:** `12-days-13-workflows` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 05:04
- **Summary:** Read, build, and edit HubSpot workflows in plain language from Claude.
- **Audience:** -
- **Topics:** HubSpot workflows, HubSpot automation, build workflows with AI, marketing automation, HubSpot Claude connector, HubSpot MCP server
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-13-workflows -->

<!-- video:12-days-14-credits -->
### Track Intent Signals and Spend HubSpot Credits from Claude | 12 Days of HubSpot Headless

- **Slug:** `12-days-14-credits` · **Channel:** HubSpot Developers · **Series:** 12 Days of HubSpot Headless, HubSpot Is Going Headless
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 02:43
- **Summary:** Choose which companies to track for intent signals and approve HubSpot Credits spend, all from Claude.
- **Audience:** -
- **Topics:** HubSpot Credits, HubSpot buyer intent, intent signals, track companies, custom intent signals, ideal customer profile
- **Questions it answers:**
- **Chapters:**
- **Links used:** [12 Days of HubSpot Headless playlist](https://www.youtube.com/playlist?list=PLS69Cwom-vKo), [HubSpot Headless (MCP server)](https://developers.hubspot.com/ai-tools/mcp)
- **Related:** -
<!-- /video:12-days-14-credits -->

<!-- video:5-monday-jobs-every-sales-rep-can-run-in-breeze-assistant -->
### Schedule Prompts in Breeze Assistant: 5 Monday Jobs for Sales Reps

- **Slug:** `5-monday-jobs-every-sales-rep-can-run-in-breeze-assistant` · **Channel:** HubSpot Developers · **Series:** -
- **Status:** drafted, not published
- **YouTube:** (not published yet)
- **Published:** -
- **Length:** 04:39
- **Summary:** Sets up a stalled-deal sweep as a scheduled prompt in Breeze Assistant, runs it once, checks the Thought for steps and replies to create follow-up tasks after a confirmation card. Then shows the other four Monday prompts on a 7:00 to 7:40 schedule, the forecast-prep chart, and the limits: five prompts, personal, no HubSpot Credits. Based on a post by Caitlin Siegrist.
- **Audience:** HubSpot sales reps and the admins who support them, who use Breeze Assistant and want Monday pipeline answers waiting before the forecast call
- **Topics:** Breeze Assistant, scheduled prompts, stalled deals, follow-up tasks, forecast prep, deal value chart, sales reps
- **Questions it answers:** How do I schedule a prompt in Breeze Assistant? · Which HubSpot AI settings do scheduled prompts need? · How do I find stalled deals in HubSpot every Monday? · Can Breeze Assistant create follow-up tasks from a scheduled prompt? · Can I save a Breeze Assistant chart to a dashboard? · Do scheduled prompts use HubSpot Credits?
- **Chapters:** 00:00 Why schedule prompts in Breeze Assistant on Monday · 00:44 Job vs task: scheduled prompts explained · 00:57 Turn on the HubSpot AI data settings · 01:10 Create a prompt in Breeze Assistant · 01:26 Schedule the prompt for Monday at 7 AM · 01:42 Run the stalled-deal prompt and check Thought for · 02:09 Create follow-up tasks on stalled deals · 02:34 The other four Monday prompts and their schedule · 03:12 Forecast prep: deal value by stage chart · 03:43 Limits: five prompts, pausing, credits, permissions
- **Links used:** [Create a free HubSpot developer account](https://app.hubspot.com/signup-hubspot/developers), [Create and manage prompts in Breeze Assistant (HubSpot docs)](https://knowledge.hubspot.com/ai/create-and-manage-prompts-in-breeze-assistant), [Generate data visualizations with Breeze Assistant (HubSpot docs)](https://knowledge.hubspot.com/ai/generate-data-visualizations-with-breeze-assistant), [Join the HubSpot builder and developer community](https://developers.hubspot.com/community), [Subscribe to HubSpot Developers](https://www.youtube.com/@HubSpotDevelopers?sub_confirmation=1), [Use Breeze Assistant (HubSpot docs)](https://knowledge.hubspot.com/ai/use-breeze-assistant)
- **Related:** -
<!-- /video:5-monday-jobs-every-sales-rep-can-run-in-breeze-assistant -->
