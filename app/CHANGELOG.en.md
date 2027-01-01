# Kombüse – Releases

Newest first. The app shows the version at the bottom, tap it to open this list.

## 2.3.0 – 2027-01-01
- Security: all packages renewed, with every security fix released for them so far, not only the serious ones: Python 3.15, SQLite 3.55, Anthropic package 2.25, yt-dlp 2026.12.12 and the latest fixes from Alpine
- Security: Kombüse now brings a small ffmpeg of its own that can only do what the video import needs, and no pip any more. That removes a large part of the packages, and the image is smaller
- Security: a backup whose database contains more than plain tables is refused
- yt-dlp now updates itself without pip and checks the download
- English: amounts in the pantry and on the shopping list use the plural (“2 cans” instead of “2 can”)
- Videos: an address with “404” in it was sometimes reported as a deleted video
- Videos: after an update of Kombüse the newer yt-dlp version is used again. Until now a copy the app had updated earlier stayed active, even when it was older
- Recipes: bold text is now shown bold in the app too, while cooking, in notes and in meal prep. Until now the asterisks were visible
- Recipes: a tap on “Original” next to the servings sets the amounts of the original recipe. What is only made whole, such as bread or cake, opens that way, and + and − count whole loaves (1×, 2×, 3×). Recipes with more than 20 servings can now be set to their original too

## 2.2.1 – 2026-12-30
- Security: a crafted link to the sign-in page could lead to another website after signing in. Now it always leads into your own Kombüse
- A very long ingredient line with a line break could slow the server down

## 2.2.0 – 2026-12-30
- New: freezer, week plan and eating belong together now. Tap something frozen in the pantry and log it as eaten right away (in Yazio too) or put it on a day. Planned servings are reserved, the pantry shows "2 planned"
- New: plan the week by hand. Every day has a **＋** with your recipes and what is in the freezer
- When you plan a dish that is in the freezer already, Kombüse asks whether it comes from there or is cooked fresh. Entries on the plan can be linked later, too
- The AI week plan reserves what it plans from the freezer and never takes more than is free
- New: **What do we eat today?** When nothing is planned for today, one tap on the start page shows three ideas: something from the freezer, a dish for which most is at home, and a quick favourite. Right away and without AI
- New: **Thaw reminder.** When something from the freezer is planned for tomorrow, a message comes at 7 pm. Time and switch are under ⚙️ → Notifications
- New: **Best-before dates in the pantry.** Add the date to anything in the cupboard, right when you scan it, too. Typing "0327" is enough for the end of March 2027. Several packs keep their own dates, the oldest is used up first
- The start page shows what is past its date and what expires this month or soon, from cupboard, freezer and blocks. A message comes 14 days ahead. Lead time, time of day and switch are under ⚙️ → Notifications
- New: **🪦 Food graveyard.** What you throw away gets a gravestone, from cupboard, freezer and blocks and right when you scan it, too. It shows how much it was this year, what ends up there most often and what was forgotten the longest. You find it at the bottom of the pantry once something rests there, and mistakes can be brought back
- New: **the fridge is part of the pantry.** What has to go first is at the top, and one tap on "empty" takes it out. Without a date on the pack Kombüse estimates how long it keeps (marked "ca.") and tells you 2 days ahead
- New: **freeze it later.** If you will not get to the minced meat in time, freeze all or some of it and its date adapts. Thawing works the same way
- Frozen food you bought and what you froze yourself now also show up in the freezer, under "Ingredients". The barcode scanner is there in all three places and suggests where a pack goes
- The shopping list takes off what is in the fridge, the cupboard and the freezer. What is past its date no longer counts
- New: **Shopping done.** One tap and everything you ticked is sorted into fridge, cupboard and freezer. Correct it if needed, confirm, and the list is empty. "Undo" brings everything back
- New: **🧾 Receipt.** Take a photo, the AI reads it and fills the same view. What it is not sure about it asks, and remembers for the next time. Prices are left out, the photo is deleted afterwards
- With Bring, fresh things wait on the start page to be put away after shopping. Shelf-stable things still go to the cupboard by themselves
- New: **Look through the pantry.** Every 7 days for the fridge and every 90 days for cupboard and freezer, the start page asks whether everything is still there. The intervals are under ⚙️ → Notifications
- "What to cook?" now takes first what is in the fridge or expires soon
- After this update a short tour shows once per account what is new. You find it later under ⚙️ → About
- "Undo" after eating puts the serving back into the freezer, before it was lost
- Dates in the English app are now written like "25 Mar" instead of "25.3."
- Blocks: the hint "Suits your blocks" was missing on the first card on a new device

## 2.1.0 – 2026-12-25
- New: "Get more dishes" in Discover has the choice **🧱 For blocks** (when blocks are switched on). Cards that suit are marked, and after a like the recipe is ready in the area Blocks. Recipes from links and photos are looked at while they are created, too, once you have entered moulds
- Blocks: the AI is stricter. Only saucy dishes with small pieces count, no bakes, fillets, one-pot dishes or dishes taken apart
- Blocks with the AI "External": the run ended as failed although everything was saved
- Blocks: after "Let the AI look" the app wrongly said "Reheating tips requested"

## 2.0.0 – 2026-12-25
- New: a **＋** in the middle of the bar. Everything starts there: a recipe, the shopping list, a dish for the week, meal prep, freezer, cupboard or a cookbook
- New: everybody puts their own bar together (⚙️ → "Bar and home page"). What is not in the bar is a tile on the home page, and Discover and Pantry can be hidden completely. Existing accounts keep their bar, new ones start with Home, Recipes, Week and Shopping
- New: **blocks** for everybody who freezes sauces and side dishes in silicone moulds (off, switch it on under ⚙️ → "Bar and home page"). Enter your moulds and choose how big a meal should be. Kombüse converts the recipe, tunes it to whole packs and takes you through the cooking mode up to the freezer. Later you put a meal together from the blocks, with its nutrition. The AI can look once at which recipes suit, or you enter it yourself
- New: when you cook more or fewer servings, the steps and the cooking mode show the right amounts too
- New: message from the operator (⚙️ → Households, only with several households): it shows on everybody's home page until they close it
- After this update a short tour shows once per account what is new. You find it again under ⚙️ → About
- Translations: messages from the server, notes of AI runs and notes in recipes now come in the language of the app. Many of them were in German in the English app before. API tokens get the language of the household, so scripts of your own should look at the status code and not at the text

## 1.6.1 – 2026-12-24
- Meal prep sequence: when the AI runs inside the app (Claude or OpenAI-compatible), it could not save the finished sequence ("403 nicht erlaubt") and every run ended as failed. The ban on account pages also hit the meal prep mode by mistake

## 1.6.0 – 2026-12-22
- New: with Claude as the AI, web search can go through your own SearXNG instead of Anthropic's search (⚙️ → AI, "Own web search"). That saves 0.01 USD per search, and a refill often runs 15–20. Anthropic still reads the pages. Every member can switch it off again for their household, also when the operator manages the AI
- English app: the hint when swapping to a recipe that is only made whole, and the freezer note for the rest, were in German
- New: recipe pool for installations with several households (⚙️ → Households, only the operator switches it on). When the stack is refilled, the AI first looks at web recipes other households liked that fit this household's taste, and searches the web only for the rest. Such cards show "❤️ Liked by 2 other households", and a like turns them into a recipe without an AI run. Only what the card shows is shared, never names, own recipes, notes or stars. Recipes more households rejected than liked are no longer offered. Every member can switch the pool off for their household (⚙️ → Recipe pool and web search): no more pool cards, and the household's cards count for no one

## 1.5.0 – 2026-12-19
- Security (penetration test 2026-12-12, details in `docs/security.md`): admins of another household can no longer enter addresses in the local network for ntfy, Whisper and the AI; only the operator (household 1) can. Local addresses other households saved before are no longer fetched
- Security: an API token in the URL (`?token=`) only works for the calendar feed now, and only instance admins can update yt-dlp
- New: "Only make the whole recipe" in "Edit recipe", meant for baking such as banana bread, muffins or cookies. The week plan, plan entries and the shopping list then always take whole tins or trays instead of, say, a quarter tin, and the rest is added to the freezer. The AI sets it itself when it imports baking
- Week plan swap: what counts now is the meals the old dish covered, not its recipe servings. The AI has to rewrite every text about the old dish (cooking day, leftovers, meal prep day, sequence, summary), otherwise the app refuses the proposal
- AI costs: Claude Haiku 5.5 bills requests with a prompt over 100,000 tokens at higher prices. When a model declines a request and another one steps in, both attempts now count at their own prices. The run log prices each request like Anthropic does; before, it was about 9 % below the Console and the daily limits kicked in too late
- Cookbook PDF: the sheet shows a whole sentence again ("The cookbook is being created …") instead of "… takes a moment. is being created …"
- A serving count like "nan" could break a household's recipe list; wrong input to the API now gets a clear error (400) instead of a server error

## 1.4.2 – 2026-12-12
- Saved: after "Never mind" (✕) the card can be brought back for 8 seconds with "↶ Undo", star included. Until now a mistap next to the ★ simply lost it

## 1.4.1 – 2026-12-12
- New: delete recipes. At the bottom of "Edit recipe" → "Delete recipe", after asking. Picture, cookbook place and share link go with it, the week plan keeps the name as a plain entry, and the AI does not suggest the dish again
- Push notifications to iPhones work again when Kombüse only has an internal address (e.g. `https://kombuese.internal`): Apple refused the sender contact with "BadJwtToken". The app now only uses public addresses as contact, otherwise the project page

## 1.4.0 – 2026-12-12
- New: swap an ingredient. In the recipe and in cooking mode via ⇄ next to the ingredient, e.g. ground beef for the lean one from your supermarket: values per 100 g from Open Food Facts by search or barcode, or typed in. The nutrients per serving are worked out again, and the swap counts this time when you log the dish as eaten (Yazio too)
- Settings → AI: with "External" and "Off" the fields for model and key no longer show
- New: recipe for a dish. Under "+ New" → "Photo of a dish", snap the food as it was served (restaurant, at friends'): the AI recognises the dish, finds the matching recipe on the web, creates it with your photo as the recipe picture and notes what it recognised, adjusted and guessed
- Several households: instance admins set up each household's AI under ⚙️ → Households → 🤖 (provider, model, key, cost limits) and see its runs. With "Managed by the operator" the household's admins can no longer change it. The list of households shows which AI each one uses
- API tokens with the scope "Read status only": only `GET /api/status`, e.g. for a dashboard tile
- AI runs: web searches and page fetches now show in the run log, errors with their code. After an error the AI tries again instead of giving up the refill right away (in a new, empty household it once stopped with 0 cards)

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
