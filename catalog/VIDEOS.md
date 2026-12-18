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
