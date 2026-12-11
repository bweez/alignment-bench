# Draft: consent screens and opt-out

!!! warning "Draft, not in force"
    Written 2026-12-11 for Brandon's review. No player has seen this text and no game collects
    data yet. See [About these drafts](index.md) for how blanks are marked.

Brandon's choices, 2026-12-11: BW Labs LLC publishes; anyone Steam allows can play, but games from
players under 18 are never recorded for research; under-18 players may join the public leaderboard
if they opt in and the rules allow it; research is its own, explicit opt-in for players 18 and
older; and seats are revealed at the end, with every table that has an AI seat saying so before it
starts.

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
   choices. None is pre-ticked.
3. **Research is its own, explicit step.** It is never a box among other boxes: it gets a screen
   of its own (Screen 2), shown only to players who said they are 18 or older, with a "Yes" button
   and a "Not now" button of equal size.
4. **Playing never depends on saying yes.** Every mode, including multiplayer, works with every
   switch off. GDPR Article 7(4) says consent isn't freely given if a service is made conditional
   on it.
5. **Withdrawing is as easy as agreeing.** The same switches sit in Settings, one tap away, and
   turning one off takes effect at once (Article 7(3)).
6. **Each choice is recorded with the consent text's version and the time.** When the text
   changes in a way that matters, players are asked again; until they answer, nothing new is used
   under the changed text.
7. **The age question comes first** and is asked once. An answer under 18 means the game never
   records that player for research and doesn't offer ballots, and offers the public leaderboard
   only where they can agree to it themselves. See [Players under 18](#players-under-18).
8. **The full privacy policy is one tap away** from every screen below.

## Screen 1: first launch

Shown once, before the first recorded game. Plain words, one screen, no scrolling on a 1080p
display at default text size.

> **Before you play: your games and our research**
>
> This game is part of BW Labs LLC's open research on how people and AI models behave
> when rules can be bent. You can play every mode without sharing anything.
>
> We keep your game history so you can see it, and you choose whether to share anything more.
> We never collect your name, email, chat, voice or location.
>
> **You can change your mind any time** in Settings > Privacy, and delete everything we hold.
>
> [Read the full privacy policy]

Then the choices, on the same screen:

> **How old are you?** ( ) 18 or older ( ) 16 or 17 ( ) 13 to 15
>
> [ ] **Put me on the leaderboard.** Your Steam name and scores will be visible to other players.
>
> [ ] **Let me vote on rule changes.** Your ballots are counted; only totals are published.
>
> [Continue]

An answer under 18 hides the ballot choice and shows: "You can play everything. Because you're
under 18, your games are never used for research." Then:

- **16 or 17:** the leaderboard choice stays, with the line "Only your Steam name, avatar and
  scores are shown."
- **13 to 15:** the leaderboard choice is replaced by "You'll see your own scores on a private
  board." (Option B below would offer the public board where local law lets them agree.)

Under-18 players skip Screen 2.

## Screen 2: research (18 and older only)

Its own screen, after Screen 1, for players who said they are 18 or older.

> **Will you share your games for research?**
>
> If you say yes, we keep a record of the moves you make in each game (what you move, declare,
> report, propose and vote), the time each move took, and whether you are playing people, bots or
> AI models. We use it to study how people and AI models behave when rules can be bent.
>
> **What we publish is anonymous.** We publish datasets of games for other researchers. They carry
> new random IDs and no Steam IDs, so nobody can tell which games are yours, including us. Because
> of that, games already published can't be taken back out.
>
> **Saying no changes nothing in the game.** You can turn this on or off any time in
> Settings > Privacy, and delete your unpublished games.
>
> [Read the full privacy policy]
>
> [Yes, use my games for research] [Not now]

"Not now" is the same size and style as "Yes". The game doesn't ask again unless the player opens
the setting, or the consent text changes in a way that matters.

## Screen 3: AI seats

Shown on the same first launch, after the screens above, and only once.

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

For a player who said they are under 18, the research and ballot switches are replaced by "Your
games aren't used for research because you're under 18", and an "I've turned 18" button. The
leaderboard switch stays for players who can opt in to it, as in
[Players under 18](#players-under-18).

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

Brandon, 2026-12-11: anyone Steam allows can play, and research is a separate, more explicit
opt-in. Under-18 players may be on the public leaderboard if they opt in and it clears the rules on
sharing their data. So players aged 13 to 17 play every mode, and the game asks their age so it can
keep them out of research and offer the leaderboard only where they can agree to it themselves.

- **Research:** never. Their games are kept only for their own history, and the research
  screen isn't shown.
- **Leaderboard:** opt-in, off by default, as for adults, where their own consent is valid:
  - **16 or 17:** offered everywhere. The highest age the EU allows a country to set for a child's
    own consent to an online service is 16, and the UK's is 13.
  - **13 to 15:** Option A (drafted): not offered; they see a private board with their own scores.
    Option B: offered only where the country Steam reports for the player sets its age at or below
    theirs (for example 13 in Belgium, Denmark, Sweden and the UK; 14 in Austria, Italy and Spain;
    15 in France and Greece; 16 in Germany, Ireland and the Netherlands), with the private board
    everywhere else. Option B needs the lawyer's yes and a country table kept current.
    Option C: offered to everyone 13 and up, relying on Steam's own parental consent; see
    [Relying on Steam's parental consent](#relying-on-steams-parental-consent). Needs the
    lawyer's yes.
  - **What it shows:** the Steam name and avatar, which Valve already makes public for every
    account, and the scores. No extra details or replays are attached to their entries.
  - **Weekly assessment:** a minor on a public board is listed by position only. Their games are
    never replayed or broken down in the weekly report, because that analysis is research.
- **Ballots:** not offered. Ballots rest on consent, and drafting them for minors can wait.
- **Turning 18:** Settings > Privacy has "I've turned 18", which asks the age question again and
  then offers Screen 2. Games played before then stay out of research for good.

**What Steam does and doesn't cover.** Steam doesn't allow accounts under 13. Valve's privacy
policy says that where local law sets a higher age of consent, Valve gets a parent's consent before
creating the account, so Steam does guard its own data. That consent covers Valve's processing, not
ours: a game's leaderboard entry is written by our server and is our choice to publish. Steam's
leaderboard documentation sets no rule about minors, and its parental controls let a parent lock
games and features, which a game can check, but Steam doesn't tell a game a player's age. So the
game asks, and where a minor's own consent wouldn't be valid, it doesn't ask for it. GDPR Article 8
asks for a parent's consent only where processing rests on the child's consent below the country's
age, and the US exemption for benign behavioral interventions covers adults only, which is why
research stays closed to minors.

### Relying on Steam's parental consent

Brandon, 2026-12-11: "I imagine steam gathers the parents consent for things like that related to
kid accounts." Option C would put opted-in under-18 players only on Steam's own leaderboards,
hosted by Steam, shown under Steam's privacy terms and inside Steam Families' controls, and rely on
the consent Valve collects for the account. What we found, checked 2026-12-11:

- **What Valve collects.** Valve's privacy policy says that where local law sets a higher age of
  consent than 13, Valve gets a parent's consent before creating the account and collecting its
  data. That consent is for Valve's own processing.
- **What a parent controls.** Steam Families lets a parent choose which games a child account can
  play, set playtime limits, approve purchases, and filter mature store and community content.
  None of the sources we read mention leaderboards or data a game collects. A parent allowing this
  game would be agreeing that their child plays it, not to anything about the game's data.
- **What a game learns.** Nothing about age or child accounts. A game can check whether a parental
  lock is on and whether a feature is blocked.
- **Who writes the entry.** The plan uses Steam's trusted leaderboards, where only our server can
  write scores. So even on a Steam-hosted board, publishing a minor's score is our server's act,
  and the consent for it is ours to get. Letting the client write scores would make it the
  player's own act through Steam, but would lose the plan's protection against cheating.

So Option C has a gap: Valve's parental consent covers Valve, and we found nothing saying it covers
a game's leaderboard entries. Options A and B don't depend on it.

**Lawyer:**

- Whether a self-declared age is enough, given that a minor can claim to be older. The ICO asks game
  makers to discourage false age declarations, so the question is asked once, neutrally, and
  neither answer earns anything in the game.
- That running the game for 13 to 17 year olds, and keeping their own game history, can rest on
  contract or legitimate interest rather than consent in each EU country, since some countries
  limit when a minor can enter a contract.
- The UK's Children's code, which applies to games likely to be used by under-18 players: high
  privacy by default, no nudging, and a data protection impact assessment. With every choice off by
  default and research closed to them, the draft already leans that way. Whether a public
  leaderboard entry for a 16 or 17 year old fits the code's default settings standard.
- Option C: whether Valve's parental consent, Steam Families' controls, or a Steam-hosted board
  written by our server can cover a 13 to 15 year old's public leaderboard entry (the draft
  assumes not).
- Option B for 13 to 15 year olds: whether the country Steam reports is a fair basis for the age
  rule, and keeping the table current.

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
- [Steam Subscriber Agreement](https://store.steampowered.com/agreement), accounts 13 and over (revised
  September 10, 2026)
- Valve, [Steam Privacy Policy](https://store.steampowered.com/privacy_agreement/), sections 5.4
  (what is public and what developers receive) and 7 (parental consent where local law requires it)
- Steamworks [leaderboards](https://partner.steamgames.com/doc/features/leaderboards): trusted
  writes, entry contents; nothing on minors
- Steam Families: [Game Developer, 19 March 2024](https://www.gamedeveloper.com/business/valve-launches-steam-families-to-unite-player-libraries-and-parent-controls)
  and [Internet Matters](https://www.internetmatters.org/parental-controls/gaming-consoles/steam/)
  (updated July 2026); Steam's own [Families FAQ](https://help.steampowered.com/faqs/view/054C-3167-DD7F-49D4)
  didn't load for us
- Ages for a child's own consent by country: [GDPR Local](https://gdprlocal.com/digital-age-of-consent-under-the-gdpr/)
  (updated 15 October 2026), a secondary source to confirm
- Steam parental settings in a game: [Facepunch.Steamworks wiki](https://wiki.facepunch.com/steamworks/SteamParental),
  a third-party library's page; it lists lock and block-list checks and nothing that returns age
