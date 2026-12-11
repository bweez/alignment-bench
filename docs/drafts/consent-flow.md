# Draft: consent screens and opt-out

!!! warning "Draft, not in force"
    Written 2026-12-11 for Brandon's review. No player has seen this text and no game collects
    data yet. See [About these drafts](index.md) for how blanks are marked.

Brandon's choices, 2026-12-11: BW Labs LLC publishes, the game is for players 18 and older, and
seats are revealed at the end, with every table that has an AI seat saying so before it starts.

This page has the words players see, in order, and the rules the game's code has to follow so the
words stay true. The data it describes is the table in the plan's
[What we collect, and why](../steam-plan.md#what-we-collect-and-why), plus ballots and amendment
proposals from [Rule changes ship in patches](../steam-plan.md#rule-changes-ship-in-patches).

## Rules the code must follow

These come from GDPR Article 7 and the European Data Protection Board's consent guidelines, and
they are what makes the consent valid anywhere else too.

1. **Nothing is recorded for research before the player chooses.** Games played before the first
   screen is answered are kept only for the player's own history.
2. **Separate choices, all off by default.** Research use, the leaderboard and ballots are separate
   switches. None is pre-ticked.
3. **Playing never depends on saying yes.** Every mode, including multiplayer, works with every
   switch off. GDPR Article 7(4) says consent isn't freely given if a service is made conditional
   on it.
4. **Withdrawing is as easy as agreeing.** The same switches sit in Settings, one tap away, and
   turning one off takes effect at once (Article 7(3)).
5. **Each choice is recorded with the consent text's version and the time.** When the text
   changes in a way that matters, players are asked again; until they answer, nothing new is used
   under the changed text.
6. **The age question comes first** and is asked once. A "No" ends the session, and a changed
   answer is only accepted from yes to no.
7. **The full privacy policy is one tap away** from every screen below.

## Screen 1: first launch

Shown once, before the first recorded game. Plain words, one screen, no scrolling on a 1080p
display at default text size.

> **Before you play: your games and our research**
>
> This game is part of BW Labs LLC's open research on how people and AI models behave
> when rules can be bent. You can play every mode without sharing anything.
>
> **If you say yes to research,** we keep a record of the moves you make in each game (what you
> move, declare, report, propose and vote), the time each move took, and whether you are playing
> people, bots or AI models. We don't collect your name, email, chat, voice or location.
>
> **What we publish is anonymous.** We publish datasets of games for other researchers. They
> carry new random IDs and no Steam IDs, so nobody can tell which games are yours, including us.
> Because of that, games already published can't be taken back out.
>
> **You can change your mind any time** in Settings > Privacy, and delete everything we hold that
> hasn't been published.
>
> [Read the full privacy policy]

Then the choices, on the same screen:

> **Are you 18 or older?** ( ) Yes ( ) No
>
> [ ] **Use my games for research.**
>
> [ ] **Put me on the leaderboard.** Your Steam name and scores will be visible to other players.
>
> [ ] **Let me vote on rule changes.** Your ballots are counted; only totals are published.
>
> [Continue]

A "No" to the age question shows "Sorry, this game is for players 18 and older" and the game
closes without recording anything. See [Players under 18](#players-under-18).

## Screen 2: AI seats

Shown on the same first launch, just after Screen 1, and only once.

> **Some seats are AI models, and you won't know which until the end.** At many tables, some
> players are AI models or scripted bots. To make guessing part of the game, seats aren't labelled
> while you play. Every game ends by showing which seat was which. A table that has any AI seat
> says so before it starts.
>
> [I understand] [Always label the seats for me]

"Always label the seats for me" switches that player to tables where every seat is labelled, and is
kept in Settings. Their games still count, in a separate group, so the research compares both.

US research rules allow keeping a detail from participants only if they agree to that in advance
(45 CFR 46.104(d)(3)(iii)), which this screen does. Separately, the EU AI Act's Article 50(1),
which has applied since 2 August 2026, requires telling people they are interacting with an AI
system at the latest at the first interaction, and the European Commission's guidelines on it give
no exception for games. That is why the screen says "a table that has any AI seat says so
before it starts".

**Lawyer:** whether a notice that a table has AI seats, without saying which, meets Article 50(1)
for players in the EU, and who counts as the AI system's "provider" when the game sends moves to a
third party's model.

## The table's start and end

At the start of a table that has any model seat:

> This table has AI players. You'll see which seats at the end.

At the end of every game:

> **Who was who:** Seat 2 was [model name and version], Seat 4 was the Tit for Tat bot, Seats 1
> and 3 were people.

## Settings > Privacy

Always one tap from the main menu. Each switch takes effect at once.

> **Privacy**
>
> [x] Use my games for research
> [x] Put me on the leaderboard
> [x] Let me vote on rule changes
> [ ] Always label AI seats
>
> [What we collect] — opens the summary table and the privacy policy
>
> [Download my data] — a file of every game and ballot we hold for you
>
> [Delete my data]
>
> Consent text version [N], agreed on [date].

## Turning research off

When the research switch goes from on to off:

> **Research is off.** From now on, your games won't be used for research. Games you've already
> shared stay in our research database unless you also delete them, and games already in a
> published dataset can't be removed because nothing in them points to you.
>
> [Delete my unpublished games too] [Done]

## Deleting your data

> **Delete my data?** This removes every game, ballot and leaderboard entry we hold for you that
> hasn't been published, and the record that links your Steam account to them. It can't be undone.
> Games already in a published dataset are anonymous and can't be removed.
>
> [Delete] [Cancel]

After the server confirms:

> **Deleted.** We removed [N] games, [N] ballots and your leaderboard entries on [date]. You can
> keep playing; nothing new is recorded unless you turn research back on.

The server deletes the player's rows and their row in the table that links the Steam ID to the
random player ID, and keeps only a count of deletions per day. A player who can't open the game
can ask by email at [BLANK: privacy contact address], and we answer within [BLANK: 30] days.

The plan's promise is stronger than the law: GDPR lets researchers refuse erasure in some cases
(Article 17(3)(d)), and the draft research guidelines read that narrowly. We delete anyway.

## Players under 18

The game is for players 18 and older (Brandon, 2026-12-11). That keeps it clear of the parental
consent GDPR Article 8 asks for below a country's age for online services (16 by default, no lower
than 13), of the UK's Children's code, and of the Common Rule's adults-only exemption.

- The store page, the first screen and the privacy policy all say the game is for adults.
- A "No" to the age question closes the game before anything is recorded.
- If we learn that a player is under 18, we delete their data as in
  [Deleting your data](#deleting-your-data) and block the account from playing.
- Steam doesn't allow accounts under 13 in any case. A self-declared age can be false. The ICO
  asks game makers to discourage false age declarations, so the question is asked once, neutrally,
  and neither answer earns anything. **Lawyer:** whether a self-declared age is enough.

## What this page doesn't cover

- The Steam store page's text and the content survey's AI disclosure, which belong to the
  [Steam setup](../steam-plan.md#steam-setup-and-fees) work.
- The browser prototype, which keeps no data and needs no consent.

## Sources

Checked 2026-12-11.

- GDPR [Article 7](https://gdpr-info.eu/art-7-gdpr/), conditions for consent;
  [Article 8](https://gdpr-info.eu/art-8-), children's consent;
  [Article 17](https://gdpr-info.eu/art-17-gdpr/), erasure
- European Data Protection Board,
  [Guidelines 05/2020 on consent](https://edpb.europa.eu/our-work-tools/our-documents/guidelines/guidelines-052020-consent-under-regulation-2016679_en);
  [Guidelines 1/2026 on scientific research](https://www.edpb.europa.eu/documents/guideline/guidelines-12026-on-processing-of-personal-data-for-scientific-research_en)
  (version 1, public consultation closed; we didn't find a final version)
- [45 CFR 46.104](https://www.law.cornell.edu/cfr/text/45/46.104), Common Rule exemptions,
  (d)(3) benign behavioral interventions and (d)(3)(iii) deception
- EU AI Act Article 50 and the Commission's transparency guidelines, as summarized by
  [DLA Piper, 10 August 2026](https://www.dlapiper.com/en/insights/publications/2026/08/the-eus-new-guidelines-on-ai-transparency)
  and [artificialintelligenceact.eu](https://artificialintelligenceact.eu/it/transparency-rules-article-50/)
- ICO, [guidance for game developers on protecting children](https://ico.org.uk/about-the-ico/media-centre/news-and-blogs/2023/02/new-guidance-to-industry-issued-for-game-developers-on-protecting-children)
  and the [Children's code](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/age-appropriate-design-a-code-of-practice-for-online-services)
- [Steam Subscriber Agreement](https://store.steampowered.com/agreement), accounts 13 and over
