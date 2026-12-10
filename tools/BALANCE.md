# Balance notes

How to measure, what the numbers were last time, and what's still open. "Reached Vegas" is the run win rate for the
simulation bot, 480 runs per cell unless noted (about +-4 points). See the README for how to run it.

```
node simulate-runs.js --runs 480 --workers 4 --skill regular --tier gold --out gold.json
node simulate-runs.js --compare before.json after.json
node perk-power.js                       # perks, in isolation
```

## Skill levels and difficulty (no gear)

Regular bot, 480 runs per cell, after the Endurance-8 Grit rule, interest cap 3 (Gold 2), early-stop rule gating and the
character trade-off rework (earlier table: Copper 62%, Gold 34%):

|         | Copper | Gold |
|---------|-------:|-----:|
| regular |    68% |  45% |

The jump comes mostly from Grit: every character with Endurance 8+ now starts with 2 Grit. The other skill levels were not
re-run. Re-measure them before treating the old novice/expert rows as current.

## Characters (regular bot, 40 runs each, about +-14 points per character)

| | Copper | Gold |
|---|---:|---:|
| Chevy | 83% | 68% |
| Harold | 83% (79% in a second 160-run check after Rooted was limited to Boss tables) | 55% |
| Snip Snip | 80% | 48% |
| Jeanita | 75% | 55% |
| Greg | 73% | 65% |
| Vladmira | 70% | 38% |
| Benny / Matt / Vault Dweller | 63-65% | 23-48% |
| Three Dog | 60% | 48% |
| Ronald, Nuke | 53% | 30% |

Chevy and Harold (Endurance 8) are the new leaders, which is the Grit bonus, not their traits. Nuke and Ronald trail;
Nuke's new drawback (sell ceiling 1 lower at Boss tables) is a real cost, so watch him next. The old winnings penalties
(Nuke -20%, Chevy -10%, Jeanita -15%) are gone: Chevy can't disband, Jeanita holds 1 fewer card at Saloon and High
Stakes tables, Harold's 4-card hand is offset by winning ties at Boss tables.

## Do perks matter?

Perk dependence = Vegas rate with perk shopping minus the same bot taking no perks at all (`--skill noperk`).
It was +9 on Copper and +15 on Gold before the perk rework, and is **+25 on Copper and +17 on Gold** now (Gold
is much harder overall: 33% with perks, 16% without).

`perk-power.js` isolates a perk: the dealer AI plays itself on identical decks and one side gets the perk (800+
hands, about +-3 points). Power by rarity is meant to climb, and now roughly does:

| rarity | perks (edge over a plain opponent, points) |
|---|---|
| common | Bloodhound +3, Ironclad +5, Heist +5, Trickster +6, Royal Blood +6 |
| uncommon | Showcase +6, Card Shark +10, Honest Work +10, Collector +12, Two-Tone +12, High Roller +13 |
| rare | Wide Margin +7 to +10, Kingpin +9, Momentum +10, Hazmat +11, Royal Courier +12, Jackrabbit +13, Steady Hands +13, Glass Cannon +6 |
| legendary | Lead Lined +14 (Guardian Angel isn't a per-hand perk) |

What changed: "draw a card when you play X" perks measured as *negative* (an extra draw just dilutes your deck), so
Jackrabbit, Royal Courier, Steady Hands and Scrapper (now Trickster) became "playing that card doesn't use your turn".
The economy perks (Bloodhound, Honest Work, Heist, Ironclad, Showcase, Collector, High Roller, Bounty Hunter) did
nothing, because caps are never scarce, so they became real power. Not simulated (they don't change a single hand):
Guardian Angel, Prospector, Scavenger, Bounty Hunter, Cool Head.

### Mid-run perk model (perk-power.js, 1,600 hands, about +-2.5 points)

Scaling perks are now measured at a realistic mid-run state (Kingpin +3 ceiling, Momentum +1 hand, Collector +2, High Roller
live on 1 hand in 3), not at their Turn-1 maximum (`--stack` shows the cap). Edges: Lead Lined +13, Honest Work +11,
Jackrabbit +9, Hazmat +9, Royal Courier +8, Kingpin +8, Glass Cannon +8, Card Shark +8, Two-Tone +7, Steady Hands +7,
Collector +6, Trickster +6, Wide Margin +6, Royal Blood +6, Momentum +5, Heist +5, Showcase +3, High Roller +2, Ironclad +2,
Bloodhound +2. Changes: Steady Hands moved from rare to uncommon (its edge sat at uncommon level), High Roller's winnings
bonus rose from 25% to 35% (its hand bonus only applies at Boss tables). Collector and Two-Tone kept as they are.

## Boss rules

Measured per table played under each rule (2,000 runs, stable across repeats). Before the rework, six rules meant as
handicaps helped the player. Now:

- Hostile: Iron House -7.7, Home Kings -3.6 (was No Kings, -9.6, which banned Kings for both sides), Loaded Deck -2.3
  (new: the dealer's deck has extra Jacks, Kings and a Joker), No Jacks -1.2, Light Pockets -0.9, No Backing Out -0.8.
- Neutral (within noise): Crooked Crown, Drought (now also bans disbanding), Tight, Greedy House (now +2), No Jokers,
  Stacked House, High Floor, Long Haul, Heavy Hitter (now +4 cards).
- Sandstorm reads as helpful only because the bot ignores hidden totals; it isn't measurable this way.
- Retired (still defined for old saves, no longer dealt): Royal Court and Short Deal (helped the player), No Queens
  (the bot plays Queens badly, so banning them helped it), Quick Draw and Pickpocket (inert against this AI).

Late-game escalation makes Boss tables harder in ways shown on the pre-hand screen: from stop 3 the dealer holds an
extra card, from stop 4 sells a point higher, from stop 5 triples its Kings, from stop 6 holds another card and opens
with 2 extra. Late bosses are also savvier with their Kings.

## What the bot taught us

- **Starting Grit is worth about 30 points.** One Grit is the difference between 42% and 73% for the same character,
  and it swamps every other stat. That's why Endurance only adds Grit at 10, and why Benny's drawback is "dealers
  hold an extra card" instead of a lost Grit.
- **Abilities are worth +20 points.** The same bot goes 42% to 62% when it uses abilities.
- **Giving the dealer AI extra cards makes it play worse, not better** (Heavy Hitter, Quick Draw). Hostile rules
  should restrict the player or change the deck, not just add cards.
- **A per-table number hides perk power.** Most tables are easy and win rates saturate near 90%, so a perk that
  clearly helps shows as +1 or +2. Use `perk-power.js` for power and the no-perk comparison for dependence.

## Open questions

- Several uncommon perks (Two-Tone, High Roller, Collector, Showcase) sit at +12 and could move up a rarity or lose
  a little power; Glass Cannon, Heist and Ironclad depend on having special cards.
- Harold is at the bottom of the cast (50%).
- Silver and Gold are still gentler than they could be for strong players with a full wardrobe (75% on Gold).
- The Water Chip run isn't simulated yet.

## Boss rules after the rework (480 runs each tier, lift in points per table)

Home Kings is retired. Loaded Deck now gives the dealer 1 extra Jack, King and Joker. Iron House, Loaded Deck and Light
Pockets are never dealt on stops 1-2, and Drought / Light Pockets / Iron House / Loaded Deck never share a table.
Copper: Iron House -4.7, High Floor -3.2, No Backing Out -2.5, Stacked House -2.2, Heavy Hitter -1.8 hurt; Loaded Deck +4.1
and No Jacks +2.9 read as helpful (the bot likes the extra face cards). Gold: Iron House -5.0, No Jokers -3.7, No Jacks -3.2
hurt; Drought +3.3 helps. Loaded Deck's lift flips sign between tiers, so it stays softened rather than being cut further.

## Trading post sinks and Beyond loops

New caps sinks: Strip card (25, +15 per earlier strip, 30-card floor), Patch up (65, +1 Grit up to the run's maximum, once
per visit), Restock (10 -> 20 -> 40 per stop). Beyond the Strip loops (every 4 stops): loop 1 shop prices +20%, loop 2 the
dealer wins ties, loop 3 sell ceiling -1 for both sides, and dealer decks gain 8-10s plus Jacks and Kings. Loops and the
new sinks are covered by `smoke.js` but have not been balance-simulated: the bot does not buy the new services.

