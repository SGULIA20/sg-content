# AI film series playbook ("Raat Ke Raaz" and the next ones)

Founder, 29 Dec 2026: "next videos we need proper scripts, proper joints, screen presence sequence, why and how, effect quiet matching
with Sujal ... hope you updated everything". These are the lessons of Kuldhara parts 1 to 3. Every new episode follows them, in this order.

## 1. Order of work (never skip a step)
1. **Episode script first** (docs/samples/film-sample-epN.md): the story, every line of dialogue, the narration, and the screen table
   (section 4). The founder reads and approves it before any prompt is written.
2. **Prompts** from the approved script: one per clip, with the identity block (section 6).
3. **Clips** saved to the bot as `clip <slot> <n>`. I map each clip (frames + where the speech falls) and tell him at once if a face,
   a costume or a line came out wrong, while he can still remake it the same day.
4. **Narration** in his cloned voice (films/<id>/narration.json, workflow film-voice).
5. **Edit** (section 5) → sent to him → his OK → **post** (films/<id>/, workflow film-post: YouTube with the AI flag, Instagram as a
   Trial Reel only).

## 2. The script: why and how (what part 2 and the first cut of part 3 lacked)
- **Every episode answers one question** said in its first 10 seconds (part 3: "what is behind the closed door?"), and ends on the next
  question (the cliffhanger).
- **WHY must be said out loud**: why the hero is here, why the villain wants it, why the secret was kept. If a viewer cannot answer
  "why is he doing this?" at any moment, a line or a narration line is missing.
- **HOW must be shown**: the trick is exposed on screen (the rope, the sheet), never only told.
- **Every character has an entry, a turn and an exit.** The villain is introduced, threatens the goal, and is defeated on screen
  (part 3's first cut lost Lakhan after clip 5). A side character (the boy) is not seen again without a line that brings him back.
- **Three beats per episode**: the hook mystery (clips 1-3), the turn or twist (clips 4-8), the payoff and the next hook (clips 9-12).
- **Real stakes**: a real person with a motive, not a scared child; a threat to something we care about (Kaka, his family's secret).

## 3. Dialogue density (part 2 felt light because each 8-second clip had one short line)
- At least **one line in every clip**, and in 4 or more clips **two lines** (a question and an answer, or a line and a punch line).
  Gemini handles two speakers in 8 seconds when both are in the shot.
- Lines of at most 9 words, said in the middle of the clip so the edit can cut around them.
- **5 to 8 narration lines** in SG's cloned voice join the clips: the opening reason, each turn, the moral, the next-episode tease.
- One **punch line** per episode for the hero ("Darr bechne walon ka khel khatam."), one menacing line for the villain.

## 4. The screen table (write it before the prompts)
| Clip | Who is on screen | Who speaks, what | Camera | Action and result | Joins to the next by |
|---|---|---|---|---|---|
Rules for the table:
- SG on screen in about 60% of clips; a **hero entry** in slow motion in the first third; the hero wins the last confrontation.
- The villain on screen at least 3 times: entry, threat, defeat.
- Never the same framing twice in a row (close / wide / low angle / over the shoulder alternate).
- Every clip has one **big physical moment** (a door bursting, fire, a fall, a reveal), and its result is visible.

## 5. Joints and the edit (the approved version 2 style, Sujal-like)
- **Chained clips**: each clip starts from the last frame of the one before; it ends on a movement that the next continues
  (a match cut: the torch swings out of one clip and into the next).
- **Sound bridges**: the next clip's sound starts half a second before its picture.
- **Cold open** of 2-3 seconds from the strongest moment, a bass hit, then the title.
- **Cuts of 1-2 seconds** in action, held only while someone speaks; slow motion and speed ramps on the peak of each action.
- **Effects**: whoosh and bass hit on every cut into action, a white flash frame on impacts, a small camera shake on hits, one colour
  grade (blue night, warm fire) and light grain, silence (1 second of black) before the big reveal.
- **Inserts**: one clip of 5 quick close-ups (eyes, hands, fire, the object) per episode, so the edit can cut fast.
- **Captions**: big Hindi captions low on the screen, the key word in gold; never over a face.
- **Music**: one suspense track (Kevin MacLeod, CC BY 4.0, credited) ducked under every line of dialogue and narration.
- **Truth card** (4 s) before the end when history is involved; **end card** with the next episode's name.
- **File**: under 3 minutes, about 3.5 Mbps (a crf-19 file with grain was 243 MB and would not open on his phone).

## 5b. Every prompt file carries the effects (founder rule, 30 Dec 2026: "pls make this as rule")
No film's prompts go to the founder without all of these:
1. The **cinematic block** pasted at the top of each day's chat: vertical 9:16, photoreal, starts and ends in motion, one big physical
   moment per clip, bold camera moves (crash zoom, whip pan, low-angle tracking, orbit, drone sweep), slow motion at the peak, loud
   real sound for every action, no music, no text, bright faces readable on a phone.
2. A **"Camera and sound:"** line in every clip prompt (no two clips in a row with the same framing).
3. **Chained clips**: attach each clip's last frame as the start of the next.
4. A **hero entry** for SG in slow motion, and a **crash zoom** on each clue.
5. An **edit effects** section (section 5): cold open, 1-2 s cuts in action, speed ramps, whooshes, white flash on reveals, a second
   of silence before the big reveal, gold-word captions, one ducked music track.
6. **At least one action scene** (founder rule, 31 Dec 2026, after the metro-fight Reel X-ray: "I want action sequence also"):
   a chase, a fall, a dive, a save or a rescue, filmed in slow motion with loud sound, plus an action cold open. **SG is never in a
   fight, a threat or a face-off** (Gemini refuses his avatar, and we never trick it): SG runs, jumps, dives and catches; fights and
   falls happen to other characters (police against villains, a villain slipping into the sea). No slaps or kicks on screen, no
   deepfakes of real people, and no minor in an action shot (Gemini refused Kanha).
7. A **test day** first: the face pictures plus 5 hard clips, checked before the rest are made.

## 6. Gemini limits we learned
- It refuses a real person's avatar (SG) in a **fight, a threat or a face-off**: such action happens to objects or to other characters,
  with SG out of the shot (the wall falls, the rope pulls the rig down, villagers surround the villain).
- **12 clips a day**; a busy spell slows clips; at about 80% use it stops until the reset time.
- Make every recurring character's **face picture first** and attach it whenever they appear (Lakhan); keep costumes in the identity
  block word for word, and check it in every clip (in Kuldhara the shirt drifted to a T-shirt once).
- **SG wears a new look for every new film** (founder, 30 Dec 2026), the same inside one film and its parts. Make an "SG <film>"
  full-length picture first from his face picture and attach it, not an older look, to every SG clip. Kuldhara: olive field jacket,
  striped shirt, shoulder bag, torch. Dwarka: mustard-yellow shirt open over a white T-shirt, beige trousers, brown sling bag (clip 2 kept in the olive jacket, founder 30 Dec).
- **Listen to the Hindi** in every clip: the audio can drift from the prompt.

## 7. Facts and labels
- Legends are always "kehte hain" or "lok-katha"; the historians' view is said as their view; invented characters are fiction and no
  real person is named.
- Every post carries the AI label (YouTube's synthetic-media flag, the AI line in both captions) and the music credit.
