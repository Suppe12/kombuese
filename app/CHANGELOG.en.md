# Kombüse – Releases

Newest first. The app shows the version at the bottom, tap it to open this list.

## 1.3.4 – 2026-12-12
- English: shopping list notes like “needed 3 cans, 1 can in cupboard; drained” are now fully translated (before, “im Schrank” stayed German when the recipe had a note on the ingredient)

## 1.3.3 – 2026-12-08
- More variety in the stack: a refill brings each kind of dish at most once (no more 4× scrambled eggs or 2× stew), breakfast included. The AI gets a hint when it adds a card similar to one it just added
- English: a recipe's standard tags (vegetarian, quick, meal prep …) show translated in the recipe view and the PDF, as they already did in the filters

## 1.3.2 – 2026-12-07
- Liked dishes become recipes right after “Get more”, otherwise after 5 instead of 10 minutes without swiping
- Many likes at once (e.g. 37) all go through in one import run: it takes them ten at a time instead of a long list being cut off and a few waiting for the next run. `GET /api/likes` has `?limit=` for this
- If what is left of today's AI limit is probably not enough for a job (estimated from the last runs of the same kind), it waits until midnight instead of stopping halfway. The start page then says briefly what is waiting

## 1.3.1 – 2026-12-07
- PDF on a computer: “Download” saves the file right away (instead of opening the Windows share dialog), “View” opens it on the same address, so no new sign-in
- PDF in the home screen app: “View” opens the PDF through a link that is valid for 30 minutes and needs no sign-in
- After signing in you land on the page you wanted to open (e.g. a PDF) instead of the start page

## 1.3.0 – 2026-12-07
- Cookbooks: collect recipes in your own cookbooks (a recipe can be in several), under Recipes → 📚 Cookbooks. Each cookbook as a PDF with a cover (photo collage and title), contents with page numbers, all its recipes and a designed back cover. The whole household sees every cookbook; the one who made it and admins can change it
- Long links in recipe notes (e.g. photo credits) wrap on phones instead of making the page scroll sideways

## 1.2.0 – 2026-12-06
- Timers in cooking and meal prep mode keep running when you leave the app and come back; timers that ran out meanwhile ring then
- Start page: how much of the daily AI limit is used today, in percent (shown when the AI runs in the app and a daily limit is set)

## 1.1.0 – 2026-12-05
- Short tour of the app on an account's first sign-in: home, discover, saved, recipes, week, shopping, pantry and settings. Can be skipped, starts again any time under ⚙️ → About, counts per account on every device

## 1.0.1 – 2026-12-01
- Long messages wrap on phones instead of being cut off at both sides

## 1.0.0 – 2026-11-27
- First public release
