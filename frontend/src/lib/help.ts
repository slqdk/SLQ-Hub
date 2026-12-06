// The help page's text (0.20.0): what you can ask the assistant for, section by section, with examples to try.
// Whether each thing works on this Hub right now comes from GET /hub/api/help (backend/app/ui/help_routes.py),
// which uses the same checks that decide which tools a turn is offered. Keep this in step with the tools.
import { SKILL_MAKER } from "./draft";

export interface HelpCaps {
  member: boolean;
  internet_asks: boolean;
  code: boolean;
  windows: boolean;
  browser: boolean;
  memory: boolean;
  projects: boolean;
  libraries: boolean;
  mcp: number;
  handover: boolean;
  images: { generate: boolean; edit: boolean; cutout: boolean };
  sound: { speech: boolean; music: boolean; sound: boolean; voice: boolean; separate: boolean;
    talk: boolean;             // 0.130.0: Talk's ear and voice downloaded
    haru: boolean };           // 0.131.0: Haru-4B downloaded (Talk with Haru)
  video: { t2v: boolean; i2v: boolean; flf2v: boolean };
  model3d: boolean;           // 0.67.0: TRELLIS.2 downloaded
  workflows: number;          // the owner's ComfyUI workflows (0 in a person's chats)
  git: boolean;               // 0.81.0: a git server is set up - GitHub or Forgejo (the owner's chats)
}

export type Need = "code" | "windows" | "browser" | "libraries" | "mcp" | "handover"
  | "images.generate" | "images.edit" | "images.cutout"
  | "sound.speech" | "sound.music" | "sound.sound" | "sound.voice" | "sound.separate" | "sound.talk" | "sound.haru"
  | "video.t2v" | "video.i2v" | "video.flf2v" | "model3d" | "workflows" | "git";

export interface Example {
  text: string;
  attach?: string;            // what to attach before sending ("a picture", "a song and a voice clip")
  skills?: string[];          // chosen for the new chat Try opens (0.23.0: the skill maker)
}

export interface HelpItem {
  id: string;
  title: string;
  what: string;
  examples?: Example[];
  how?: string[];             // for what is done with the buttons rather than asked for
  tips?: string[];
  needs?: Need[];             // all of them must be there
  tools?: string[];           // the assistant's tools it is about (a backend test checks every tool is here)
  owner?: boolean;            // only in the owner's chats
  member?: boolean;           // only in a person's chats
}

export interface HelpSection {
  id: string;
  title: string;
  memberTitle?: string;       // the title in a person's chats, where some of the section is not there
  intro: string;
  items: HelpItem[];
}

/** What is missing and where the owner gets it (a person is told to ask the owner). tab: Settings' tab, with its part
 *  after a slash (0.65.0: "models/images"). */
export const NEEDS: Record<Need, { missing: string; get: string; tab?: string }> = {
  "code": { missing: "Code is not allowed in your chats", get: "The owner can allow it under Settings, People." },
  "windows": { missing: "The sandbox cannot run Windows programs",
    get: "Its image needs Wine and the Windows packs; update.sh builds it. Settings, System shows the sandbox.", tab: "system" },
  "browser": { missing: "The sandbox has no browser",
    get: "Its image needs Chromium (Playwright); update.sh builds it. Settings, System shows the sandbox.", tab: "system" },
  "libraries": { missing: "Needs the embedding model", get: "Download Qwen3 Embedding under Settings, Models, Helpers for libraries; then make a library.", tab: "models/libraries" },
  "mcp": { missing: "No MCP server is connected", get: "Add one under Settings, MCP servers.", tab: "mcp" },
  "handover": { missing: "No model is chosen to take over", get: "Choose one under Settings, Assistant: When the model gets stuck, hand over to.", tab: "agent" },
  "images.generate": { missing: "Needs a picture model", get: "Download one under Settings, Models, Image models (Qwen-Image 2.1, FLUX.2 [klein], ERNIE-Image, Z-Image, Chroma).", tab: "models/images" },
  "images.edit": { missing: "Needs a model that edits", get: "Download Qwen-Image 2.1 or FLUX.2 [klein] 4B or 9B under Settings, Models, Image models.", tab: "models/images" },
  "images.cutout": { missing: "Needs Qwen-Image 2.1", get: "Download it under Settings, Models, Image models.", tab: "models/images" },
  "sound.speech": { missing: "Needs a voice model", get: "Download Røst v3 Turbo (Danish) or Chatterbox Multilingual V3 under Settings, Models, Sound, music and speech.", tab: "models/sound" },
  "sound.music": { missing: "Needs a music model", get: "Download ACE-Step 1.5 under Settings, Models, Sound, music and speech.", tab: "models/sound" },
  "sound.sound": { missing: "Needs a sound effects model", get: "Download Stable Audio 3 Medium under Settings, Models, Sound, music and speech.", tab: "models/sound" },
  "sound.voice": { missing: "Needs Seed-VC", get: "Download Seed-VC (and Mel-Band RoFormer vocals, for songs) under Settings, Models, Sound, music and speech.", tab: "models/sound" },
  "sound.separate": { missing: "Needs Mel-Band RoFormer vocals", get: "Download it under Settings, Models, Sound, music and speech.", tab: "models/sound" },
  "sound.talk": { missing: "Needs an ear and a voice for Talk", get: "Download Moonshine Streaming Small and Pocket TTS under Settings, Models, Sound, music and speech.", tab: "models/sound" },
  "sound.haru": { missing: "Needs Haru-4B", get: "Download Haru-4B F16 under Settings, Models, Sound, music and speech (and Moonshine Streaming Small, to keep your side of the conversation too).", tab: "models/sound" },
  "video.t2v": { missing: "Needs a video model", get: "Download Wan 2.2 5B Turbo (fast), Wan 2.2 5B or Wan 2.2 14B text to video under Settings, Models, Video models.", tab: "models/video" },
  "video.i2v": { missing: "Needs a video model for pictures", get: "Download Wan 2.2 5B Turbo (fast), Wan 2.2 5B or Wan 2.2 14B picture to video under Settings, Models, Video models.", tab: "models/video" },
  "video.flf2v": { missing: "Needs Wan 2.2 14B picture to video", get: "Download it under Settings, Models, Video models.", tab: "models/video" },
  "model3d": { missing: "Needs TRELLIS.2", get: "Download TRELLIS.2 (picture to 3D) under Settings, Models, 3D.", tab: "models/3d" },
  "workflows": { missing: "No workflow is added", get: "Add a ComfyUI workflow under Settings, Models, Workflows.", tab: "models/workflows" },
  "git": { missing: "No git server is set up", get: "Set up GitHub or your Forgejo under Settings, Assistant, Git server.", tab: "agent" },
};

export function has(caps: HelpCaps, need: Need): boolean {
  const [group, key] = need.split(".") as [string, string | undefined];
  if (key) return Boolean((caps as unknown as Record<string, Record<string, boolean>>)[group]?.[key]);
  const v = (caps as unknown as Record<string, unknown>)[group];
  return typeof v === "number" ? v > 0 : Boolean(v);
}

export const SECTIONS: HelpSection[] = [
  {
    id: "chat",
    title: "Chat",
    intro: "Write as you would to a person, in Danish or English. The assistant picks its own tools for the job - you "
      + "can also say which (\"search the web for...\", \"make a picture of...\"). The models run on this Hub's "
      + "own graphics card.",
    items: [
      {
        id: "ask",
        title: "Ask, explain, write",
        what: "Questions, explanations, advice, ideas, translations, letters and texts to rewrite. Answers can have "
          + "tables, formulas and code.",
        examples: [
          { text: "Explain how a heat pump works, as if I were 12" },
          { text: "Translate this email to German, friendly but formal: [paste the email]" },
          { text: "Give me ten names for a hockey podcast, each with a one-line pitch" },
          { text: "Rewrite this so it is half as long and easier to read: [paste the text]" },
          { text: "What are the pros and cons of an electric car for someone who drives 25,000 km a year?" },
        ],
        tips: ["A long chat is condensed by itself when it nears what the model can hold; start a new chat for a new "
          + "subject - it answers faster."],
      },
      {
        id: "model",
        title: "Choose the model, and how hard it works",
        what: "Under the message box: the model chip chooses the model for this chat, the Effort chip how hard it "
          + "works - Quick answers straight away, Think thinks first (for models that can), Extra thinks hardest and "
          + "has another model check the work. Thinking takes longer and helps with hard problems, maths and "
          + "planning.",
        how: [
          "Click the model's name under the message box and pick another. The first answer after a switch takes a "
            + "moment while the card loads it.",
          "Click the Effort chip and pick Quick, Think or Extra. For a model with thinking levels, the same menu sets "
            + "how hard Think thinks (Think a little, Think, Think hard); Extra always takes the hardest.",
          "The owner sets the default for plain chats and for projects under Settings, Assistant; a project can have "
            + "its own in its settings.",
          "While it thinks, Stop thinking beside the thinking makes it go on at once with what it has.",
          "The owner sets the order of the models, and the model for new chats, under Settings, Models.",
          "The owner adds models there too: from Hugging Face, from a link (picture models), or uploaded from the "
            + "computer (Upload) - a .gguf language model or an SDXL checkpoint.",
        ],
        tips: ["One step at Extra thinks at most as long as Settings, Assistant allows (8,000 tokens to begin with), at "
          + "Think half as long; then it stops thinking and acts."],
      },
      {
        id: "web",
        tools: ["web_search", "web_fetch"],
        title: "Search the web and read pages",
        what: "For anything current - news, prices, opening hours, documentation. It searches, reads the pages and "
          + "says where the answer comes from.",
        examples: [
          { text: "Search the web: what are the opening hours of Aalborg Zoo this weekend?" },
          { text: "What is new in the latest version of Python? Use the official release notes" },
          { text: "Read https://www.dr.dk and summarise the three biggest stories" },
          { text: "Find three reviews of the Sony WH-1000XM6 and sum up what they agree on" },
        ],
        tips: ["When the internet is set to Ask first (Settings, Assistant, Web), it asks before every search and "
          + "every new site, and waits for your answer in the chat."],
      },
      {
        id: "attach",
        tools: ["read_file", "view_image"],
        title: "Attach files and pictures",
        what: "Use the + under the message box (Attach files), paste, or drop files on it. Pictures are shown to "
          + "chat models that can see; PDFs and Word files are read as text; other files are read with code.",
        examples: [
          { text: "What is in this picture?", attach: "a photo" },
          { text: "Read the error in this screenshot and tell me how to fix it", attach: "a screenshot" },
          { text: "Summarise this PDF in ten bullet points", attach: "a PDF" },
          { text: "Which of these two offers is cheaper over five years?", attach: "two offers" },
        ],
      },
      {
        id: "while",
        title: "Add, stop, ask again, edit",
        what: "You stay in charge while it works.",
        how: [
          "Write while it works: it reads your message after the step it is on.",
          "Its finished steps fold into one line that says what they did; click the line for each step, and a "
            + "thought for all of it.",
          "The square button stops it.",
          "An answer that was stopped, or reached the most steps one turn may take, says Not finished: Continue goes "
            + "on from where it stopped, with what it has made so far.",
          "Under the last answer: copy it, or the circular arrow for a new answer.",
          "The pencil under a message you sent changes it and sends it again; the chat goes on from there.",
          "Search your chats from the sidebar.",
        ],
      },
      {
        id: "talk",
        owner: true,
        needs: ["sound.talk"],
        title: "Talk with it, in English",
        what: "Talk with the chat's model as on the phone: Talk, under the message box, listens to you and says the "
          + "answer aloud as it is written. What you say goes into the chat as your message, so the conversation is "
          + "kept, and the model can use its tools as in any chat.",
        how: [
          "When Talk opens it gets the chat ready - the model loaded and the chat read - so the first answer comes "
            + "as quickly as the rest. You can start at once: what you say is sent when it is ready.",
          "Hands-free: just talk - it sends what you said when you pause; what you say while it thinks is sent in "
            + "place of the answer it was working on. It does not listen while it speaks (its own voice would come "
            + "back into the microphone): Stop ends its voice. With a headset, turn on Talking stops it.",
          "Push to talk: hold the button - or Space, when the cursor is not in the message box - and let go to send.",
          "Choose the voice in the bar: it says a sentence in the new voice.",
          "English only, both ways. Hearing and speaking run on the Hub's processor, so the graphics card keeps the "
            + "chat model; Words back, answer begins and first sound show what each step took.",
        ],
      },
      {
        id: "haru",
        owner: true,
        needs: ["sound.haru"],
        title: "Talk with Haru",
        what: "A voice conversation with Haru-4B, a model that listens and speaks at the same time, as a person does: "
          + "you can talk over it, and it says \"mm-hm\" while you talk. It chats rather than knows - no tools, no "
          + "facts to rely on - and the chat keeps the conversation, both sides, for the chat's model to read.",
        how: [
          "Open Talk under the message box, choose Haru in the bar and press Call Haru. Haru speaks first; just talk. "
            + "Hang up ends it, and the conversation is kept in the chat as one message.",
          "Use headphones: Haru hears what your speakers play and would answer itself - the microphone goes to "
            + "Haru as it is, without echo cancellation. Test sound in the bar plays two beeps; while you talk, the "
            + "bar shows whether Haru's sound arrives and plays.",
          "Haru's card says who Haru is, how you know each other and where you talk - in English, which is what Haru "
            + "speaks here (it speaks no Danish).",
          "Haru has the whole graphics card while you talk: the chat's model leaves it, and your next message loads "
            + "it again. A conversation lasts at most 30 minutes.",
          "Your side is heard on the Hub's processor (Moonshine, Talk's ear) while you talk, for the chat to keep.",
        ],
      },
      {
        id: "plans",
        tools: ["todo_write", "task"],
        title: "Bigger jobs: checklists and helpers",
        what: "For a job with several steps it keeps a checklist you can follow. For research that reads many pages "
          + "or files, it can send helpers that work on one part each and report back.",
        examples: [
          { text: "Plan our move to a new house: make a checklist and work through it with me" },
          { text: "Compare the five most sold heat pumps in Denmark - price, noise and efficiency. Use a helper for each" },
          { text: "Go through all the files in this project and list what each one does" },
        ],
      },
      {
        id: "questions",
        tools: ["ask_user"],
        title: "Questions with buttons",
        what: "When a choice is yours and there are real options - a style, a size, which of three - the assistant "
          + "asks on a card with buttons and waits for your answer. You can also write your own answer on the card, "
          + "or simply write a message instead.",
        examples: [{ text: "Make a birthday invitation - ask me about the style and the colours first" }],
      },
      {
        id: "long",
        tools: ["chat_history"],
        title: "Long chats",
        what: "A long chat stays sharp: older tool output is kept short, and near the model's limit the earlier part "
          + "is condensed into notes - the goal, decisions, files, what is done and what is next. Anything from "
          + "before can still be looked up: the assistant searches the whole chat when it needs a detail.",
        examples: [
          { text: "What did we decide about the jump height earlier in this chat?" },
          { text: "Find the error message from the first build and explain it again" },
        ],
      },
      {
        id: "long-owner",
        title: "Notes, and continuing in a new chat",
        what: "A fresh chat answers better than a very long one. You can start one that carries the work on.",
        how: [
          "The ⋯ menu at the top of a chat: Notes shows what the earlier part was condensed into - correct it there "
            + "if something is wrong or missing.",
          "Continue in a new chat (the ⋯ menu, or the hint under a long chat's last answer): the assistant writes "
            + "notes from this chat, and a new chat starts from them, with the same files and settings. The old chat "
            + "is archived as it is - the new one links to it and can still look things up in it.",
        ],
        owner: true,
      },
      {
        id: "archive",
        title: "Archive chats",
        what: "Chats you are done with leave the list without being deleted: they wait under Archived, at the top of "
          + "the menu, as they were.",
        how: [
          "Point at a chat in the list and click the box beside it - or Archive in the chat's ⋯ menu. The note that "
            + "says so has an Undo.",
          "Archived, at the top of the menu: open an archived chat to read it or go on with it - a new message puts "
            + "it back in the list - or Unarchive it there. The search in the list finds archived chats too.",
          "Chats that a newer chat continues (Continue in a new chat) are archived by themselves. Older ones still in "
            + "the list: Archived offers to archive them all at once.",
        ],
        owner: true,
      },
      {
        id: "handover",
        tools: ["escalate"],
        title: "A stronger model when it gets stuck",
        what: "If the model repeats itself, fails three times in a row, or asks for help, the turn goes on with the "
          + "model chosen in Settings, Assistant - the chat says so.",
        examples: [{ text: "This is hard - hand it over to the stronger model if you get stuck" }],
        needs: ["handover"],
      },
      {
        id: "export",
        title: "Export a chat",
        what: "The ⋯ menu at the top of a chat: Export as Markdown, or Export for troubleshooting - a ZIP with "
          + "everything about the chat. Send that ZIP when something goes wrong.",
        owner: true,
      },
      {
        id: "device",
        title: "Your chats stay on this device",
        what: "The Hub answers and keeps nothing. To move your chats to another device, or keep a copy: your name at "
          + "the bottom left, Export all chats - and Import chats on the other device.",
        member: true,
      },
    ],
  },
  {
    id: "documents",
    title: "Documents and files",
    intro: "Each chat has its own folder, and a project has one for all its chats. The assistant reads, writes and "
      + "changes files there. Every file it makes or changes is listed under its answer, to open or download - or "
      + "all of them as one ZIP with Download all - and Files at the top of the chat shows the whole folder, which "
      + "its ZIP button downloads. A web page - a game, a small app - has Run: it opens in a new tab with its "
      + "scripts on, and the files it links to beside it; it cannot reach the Hub or keep anything in the browser.",
    items: [
      {
        id: "read",
        tools: ["read_file"],
        title: "Read and sum up documents",
        what: "PDF, Word, text, Markdown, CSV, Excel and code files - attached, or already in the folder.",
        examples: [
          { text: "Sum up this report: the decisions, who does what, and the deadlines", attach: "a report" },
          { text: "Compare these two contracts and show the differences in a table", attach: "two contracts" },
          { text: "What does the manual say about resetting the device to factory settings?", attach: "a manual" },
          { text: "Check this text for spelling and grammar and list what you changed", attach: "a document" },
        ],
      },
      {
        id: "write",
        tools: ["write_file", "bash"],
        title: "Write documents",
        what: "Notes, letters, reports and Markdown directly; Word (.docx), Excel (.xlsx) and PDF files are made "
          + "with code in the sandbox.",
        examples: [
          { text: "Write a one-page project brief as a Word file: goal, scope, timeline and risks" },
          { text: "Make an Excel sheet for a monthly budget with formulas for the totals" },
          { text: "Turn these notes into a tidy document with headings, and save it as a PDF: [paste the notes]" },
          { text: "Write a polite complaint to the shop about a broken washing machine" },
        ],
        tips: ["Word, Excel and PDF files need code; plain text and Markdown files do not."],
      },
      {
        id: "change",
        tools: ["edit_file", "move_file", "delete_file", "search_files", "list_files"],
        title: "Change, sort and find files",
        what: "It edits files in place and moves, renames and deletes them. In a project the history keeps every "
          + "change.",
        examples: [
          { text: "Fix the spelling in notes.md" },
          { text: "Rename report.docx to 2026-10 status.docx and move it to the reports folder" },
          { text: "Find every file that mentions invoice 2026" },
          { text: "Put the PDFs in a folder of their own, sorted by year" },
        ],
      },
      {
        id: "artifacts",
        tools: ["artifact"],
        title: "Pages, diagrams and documents beside the chat",
        what: "An artifact opens in the panel on the right: a web page, a React component, a drawing (SVG), a "
          + "diagram (Mermaid), a Markdown document or code. Ask for changes and it changes the same one; the ⋯ menu "
          + "opens it again.",
        examples: [
          { text: "Draw a flowchart of how we order and pay for groceries" },
          { text: "Make an interactive calculator for what a heat pump saves per year" },
          { text: "Make a one-page overview of these numbers as a web page with charts", attach: "a CSV or Excel file" },
          { text: "Make a timeline of the Danish monarchs since 1900" },
        ],
      },
      {
        id: "data",
        tools: ["bash"],
        title: "Tables and data",
        what: "CSV and Excel files are worked through with Python in the sandbox: totals, cleaning, charts.",
        examples: [
          { text: "Show the totals per month in sales.xlsx and draw a bar chart" },
          { text: "Clean this CSV: remove duplicates, fix the dates, and save it as clean.csv", attach: "a CSV" },
          { text: "Which ten customers bought the most last year?", attach: "a spreadsheet" },
        ],
        needs: ["code"],
      },
      {
        id: "libraries",
        tools: ["library_search"],
        title: "Search your libraries",
        what: "Manuals, papers and notes in a library (Libraries in the sidebar) are searched by their text and by "
          + "what their pages show. Turn a library on for a chat with the + under the message box, or for a project.",
        examples: [
          { text: "Search the manuals: how do I clear error E42 on the dishwasher?" },
          { text: "What do our notes say about the heating system's service interval?" },
        ],
        needs: ["libraries"],
        owner: true,
      },
      {
        id: "projects",
        title: "Projects",
        what: "A project keeps files, instructions and chats together (the + beside Projects in the sidebar). Its "
          + "instructions are followed in every chat in it, and its folder can be a clone of a git repository: the Hub "
          + "pulls and pushes by itself, and your PC clones the repository.",
        examples: [
          { text: "Read the files in this project and write a README that explains them" },
          { text: "Update the price list with the new prices from the attached offer", attach: "an offer" },
        ],
        how: ["The project's page has its chats, its files, its settings (the instructions, and the repository its "
          + "folder is a clone of) and its history.",
          "A folder with nothing in it does not go to the repository - git keeps no empty folder. The top bar says "
            + "\"empty folder not in git\" beside the repository; put a file in it and the next sync takes it.",
          "A chat outside a project moves into one from its ⋯ menu: Move to a project - a new one or one there is. "
            + "Its files go into the project's folder; nothing there is overwritten."],
        owner: true,
      },
    ],
  },
  {
    id: "images",
    title: "Images",
    intro: "Pictures are made and changed on the graphics card; while it works the chat model steps aside and comes "
      + "back afterwards. A picture takes 15-90 seconds, more when its model has to load first.",
    items: [
      {
        id: "make",
        tools: ["image_generate"],
        title: "Make a picture",
        what: "Describe what you want: the subject, the style, the light, any text that must be in it. With more than "
          + "one picture model downloaded, the picture chip under the message box chooses the one for the chat "
          + "(Settings, Assistant, Images sets the default).",
        examples: [
          { text: "Make a photorealistic picture of a red fox in fresh snow at dawn" },
          { text: "A poster for the club's Christmas party with the text \"Jul i Hallen 2026\"" },
          { text: "A cartoon of a moose playing ice hockey, wide format" },
          { text: "Give me four logo ideas for a coffee bar called Bønne" },
          { text: "A quick draft: a cosy reading corner with a green armchair - fast" },
        ],
        tips: [
          "Say the shape or size: square, portrait, wide, or exact pixels such as 1920x1080.",
          "\"fast\" uses a turbo model for a quick draft; ask for up to four pictures to choose from.",
          "Name a model to use another one for a single picture.",
          "At the Effort Extra each picture is checked before you get it - arms, hands and legs too many or missing, "
            + "melted shapes - and one with a mistake is made again; under the picture, Show the tries it threw away. "
            + "If no try comes out right, you get the best one and suggestions for the prompt.",
        ],
        needs: ["images.generate"],
      },
      {
        id: "edit",
        tools: ["image_edit"],
        title: "Change a picture",
        what: "Change, add or remove things, change the style, or combine up to ten pictures.",
        examples: [
          { text: "Change the background to a beach at sunset", attach: "a picture" },
          { text: "Remove the person on the left", attach: "a picture" },
          { text: "Make it look like a watercolour painting", attach: "a picture" },
          { text: "Put the dog from the first picture into the living room in the second", attach: "two pictures" },
          { text: "Now give it a red collar too" },
        ],
        tips: ["The result keeps the proportions of the picture whose scene stays - the living room above.",
          "Each change starts from the newest version, saved under the answer; say \"from the original\" to start "
          + "over."],
        needs: ["images.edit"],
      },
      {
        id: "loras",
        title: "LoRAs: your own people, things and styles",
        what: "A LoRA is a small add-on that teaches a picture model one thing - a person, a product or a style. Add "
          + "one in Settings, Models, LoRAs (a .safetensors file); it works with the picture models of its family.",
        examples: [
          { text: "Draw our CX9020 controller on a workbench (with the CX9020 LoRA ticked in the picture menu)" },
          { text: "Make a Christmas card of the family (with your watercolour style LoRA ticked)" },
        ],
        how: ["The picture menu under the message box chooses the picture model and turns LoRAs on for every "
          + "picture in the chat - the assistant cannot pick others. A LoRA that is on shows above the message box.",
          "Categories: give a LoRA one in its settings (People, Styles, your own), and the picture menu shows each "
          + "category as a folder - LoRAs without one first. A training gives its LoRAs its own category, by what it "
          + "learns unless you set one; change it there and its LoRAs move along.",
          "A LoRA works only with picture models of its family: the menu keeps the others in a last folder, \"For other "
          + "picture models\", greyed out with the model they need, and one that is on but does not fit the chat's model "
          + "is struck through.",
          "Under every picture: the model that made it and the LoRAs it used - or which were left out, and why.",
          "Its trigger word is put in the prompt for you. Strength 1 is as trained, lower is a lighter touch; the "
          + "picture menu has a slider for each LoRA you tick.",
          "A slider LoRA (its maker says so) moves one quality - plus for more, minus for the opposite - with "
          + "strengths from -10 to 10. Mark it in the LoRA's settings; a file named \"...slider...\" is marked for you.",
          "Only you can use LoRAs - people's chats and apps never see them."],
        owner: true,
      },
      {
        id: "lora-training",
        title: "Train a LoRA on your own pictures",
        what: "Settings, Models, LoRAs, Train a LoRA teaches FLUX.2 klein 4B, 9B or 9B uncensored - or one of your "
          + "SDXL models, such as RealVisXL or Pony - a thing, a person or a style from 15-40 of your pictures, here "
          + "on the card. It needs the trainer turned on (COMPOSE_PROFILES=training on the VM).",
        examples: [
          { text: "New training: CX9020 controller, trigger word cx9020x, 25 photos of it" },
          { text: "Then: tick the CX9020 LoRA in a chat's picture menu, and ask for cx9020x in a control cabinet" },
        ],
        how: ["Add the pictures, let the chat model write the captions (Produce Now at the captions, or type them), "
          + "then Produce Now at the bottom starts the training. The card is busy for a few hours - chats and pictures "
          + "wait.",
          "Every 250 steps it saves a checkpoint with sample pictures. Choose the step that looks right and Add as "
          + "LoRA.",
          "To try a v2 - other pictures, captions, steps, a new trigger word or another model to train on - Duplicate "
          + "the training: the copy gets the pictures and captions, and v1 keeps its checkpoints.",
          "The training page's Which step? and Make it better buttons, and the ? at Steps and Rank, explain how to "
          + "choose and what to change.",
          "The first training on a model downloads its files: about 16 GB for klein 4B, 35 GB for klein 9B. klein 9B "
          + "is gated on Hugging Face: accept its licence there and add a Hugging Face token under Settings, Models, "
          + "Sign-ins for downloads first - or upload its base "
          + "model files from the computer (Base model files, on the training). A LoRA works only with the model size "
          + "it was trained on.",
          "klein 9B uncensored trains the same model with ponpoke's uncensored text encoder, the one FLUX.2 [klein] 9B "
          + "uncensored makes its pictures with (its 16.4 GB file is shared, not downloaded twice). The encoder only "
          + "lets a prompt through - what klein never learned, it learns from a LoRA. Its LoRAs fit both klein 9B "
          + "picture models.",
          "An SDXL model you upload (Settings, Models, Image models, Upload) can be trained on too: it is listed under "
          + "Train on.",
          "Only you can train or use LoRAs."],
        owner: true,
      },
      {
        id: "cutout",
        tools: ["image_remove_background"],
        title: "Cut out the subject",
        what: "A PNG of the subject with a transparent background - for a logo, a product photo or a sticker.",
        examples: [{ text: "Remove the background from this photo", attach: "a photo" }],
        needs: ["images.cutout"],
      },
      {
        id: "transform",
        tools: ["image_transform"],
        title: "Crop, resize, rotate, convert",
        what: "Plain picture work without AI: crop, resize, rotate, flip, black and white, brightness, contrast, "
          + "sharpness, blur, a square with padding - and PNG, JPEG or WebP at the quality you want.",
        examples: [
          { text: "Crop it to a square and make it 1080 pixels wide", attach: "a picture" },
          { text: "Make it black and white and a little brighter", attach: "a picture" },
          { text: "Convert it to JPEG at 80 % quality so it gets smaller", attach: "a picture" },
        ],
      },
      {
        id: "look",
        tools: ["view_image"],
        title: "Look at pictures",
        what: "Chat models that can see look at pictures themselves: what is in them, what is wrong, what something "
          + "is.",
        examples: [
          { text: "Write a short caption for this photo for Facebook", attach: "a photo" },
          { text: "What plant is this, and how do I look after it?", attach: "a photo" },
          { text: "What do these warning lights on the dashboard mean?", attach: "a photo" },
        ],
      },
      {
        id: "ocr",
        tools: ["image_ocr"],
        title: "Read the text in a picture",
        what: "OCR for scans and long printed text, in Danish, English or German.",
        examples: [
          { text: "Read the text in this scanned letter and save it as a text file", attach: "a scan" },
          { text: "Type out the recipe in this photo", attach: "a photo" },
        ],
      },
    ],
  },
  {
    id: "sound",
    title: "Sound and music",
    intro: "Speech is made on the processor, so the chat model stays loaded. Music, sound effects and voice "
      + "changes run on the graphics card: seconds for an effect, a few minutes for a song. Every sound is saved as "
      + "a file that plays under the answer.",
    items: [
      {
        id: "speech",
        tools: ["speech_generate"],
        title: "Read text aloud",
        what: "Danish with Røst v3 (the voices Mic and Nic), English and many other languages with Chatterbox "
          + "Multilingual (23 languages) - or in any voice from a clip of 10-20 seconds of someone speaking. With "
          + "VoxCPM2 (30 languages), a voice from a description - gender, age, character - said in a mood.",
        examples: [
          { text: "Read this aloud in Danish with the voice Nic: \"Velkommen til SLQ Hub\"" },
          { text: "With VoxCPM2: an old grandfather, deep and warm, saying \"Glædelig jul, Alberte og Johanne\" from the heart" },
          { text: "Make an MP3 of this announcement in English: [paste the text]" },
          { text: "Read the text in my voice", attach: "a 10-20 s recording of you speaking" },
        ],
        tips: ["It takes several seconds of work per second of speech.",
          "With Røst v3 listening check downloaded, each Danish sentence is heard back and said again when its end "
          + "is cut short (\"... og Johanne\" coming out \"... og Joh\").",
          "VoxCPM2 makes a new voice each time it reads a description: to keep one, make it once and give that "
          + "file as the voice; the mood (\"sad and quiet\") still works with it. Describe in English."],
        needs: ["sound.speech"],
      },
      {
        id: "music",
        tools: ["music_generate"],
        title: "Make music",
        what: "A whole song with vocals and lyrics, or instrumental: the style, the mood, the instruments, the "
          + "tempo, the key and the length (up to 5 minutes).",
        examples: [
          { text: "A 30-second upbeat jingle for SLQ Hub, electronic, no vocals" },
          { text: "Write and make a Danish rock song about winter hockey, 2 minutes, with a chorus everyone can sing" },
          { text: "Calm piano music for a slideshow, 3 minutes" },
          { text: "A song in the sound of this clip", attach: "a clip of a song" },
        ],
        tips: ["One request makes the whole piece: put every instrument and any solo in it. Pieces made separately "
          + "do not fit together."],
        needs: ["sound.music"],
      },
      {
        id: "effects",
        tools: ["sound_generate"],
        title: "Sound effects",
        what: "Short sounds from a description: horns, doors, weather, crowds, machines.",
        examples: [
          { text: "An ice hockey arena horn at the end of a period, 3 seconds" },
          { text: "Rain on a tin roof, 20 seconds" },
          { text: "A door creaking slowly open in an old house" },
        ],
        needs: ["sound.sound"],
      },
      {
        id: "remake",
        tools: ["music_remake"],
        title: "Re-make a song",
        what: "The same melody and lyrics in another style - or with the sound of a clip from another song, such as "
          + "a live recording's audience and hall.",
        examples: [
          { text: "Re-make this song as a live concert with a cheering audience and a big hall", attach: "a song" },
          { text: "Make the first song sound like the clip from the second", attach: "a song and a clip" },
          { text: "Make a jazz version and keep the lyrics: [paste the lyrics]", attach: "a song" },
        ],
        tips: ["Give the lyrics to keep the words. Without a clip the song keeps its own sound and the prompt says "
          + "what changes; ask it to keep more (or less) of the original recording to stay closer to it (or freer)."],
        needs: ["sound.music"],
      },
      {
        id: "live",
        tools: ["bash", "sound_generate"],
        title: "The same recording, only live",
        what: "Keeps the recording exactly and adds a big hall and an audience with effects - a crowd made by the "
          + "sound effects model when it is there.",
        examples: [
          { text: "Keep this exact recording, but make it sound live: a big hall and a cheering audience", attach: "a song" },
          { text: "Add more hall, and let the audience cheer louder at the end" },
        ],
        needs: ["code"],
      },
      {
        id: "stems",
        tools: ["audio_separate"],
        title: "Vocals and music apart",
        what: "Splits a song into the vocals and the accompaniment - for karaoke, a remix or a cappella.",
        examples: [
          { text: "Make a karaoke version of this song", attach: "a song" },
          { text: "Give me only the vocals from this song", attach: "a song" },
        ],
        needs: ["sound.separate"],
      },
      {
        id: "voice",
        tools: ["voice_convert"],
        title: "Another voice",
        what: "Makes a recording sound as if someone else sang or said it: the words, timing and melody stay. In a "
          + "song the vocals are taken out, changed and put back.",
        examples: [
          { text: "Make this song sound as if I sang it", attach: "a song and a 10-30 s clip of your voice" },
          { text: "Change the voice in this recording to the voice in the clip", attach: "a recording and a voice clip" },
        ],
        tips: ["A clip cut from another song works as the voice. Only use a voice you have the right to use."],
        needs: ["sound.voice"],
      },
      {
        id: "mix",
        tools: ["bash"],
        title: "Mix and edit sound",
        what: "With ffmpeg in the sandbox: mixing, cutting, fading, converting.",
        examples: [
          { text: "Put the speech over the music, with the music at 30 % volume" },
          { text: "Cut the first 10 seconds and fade out over the last 5" },
          { text: "Convert all the WAV files in the folder to MP3" },
        ],
        needs: ["code"],
      },
    ],
  },
  {
    id: "video",
    title: "Video",
    intro: "Short video clips (5 seconds by default, up to 10) are made on the graphics card and saved as MP4 files "
      + "that play under the answer. A clip takes minutes, so it makes one at a time. The clips have no sound.",
    items: [
      {
        id: "describe",
        tools: ["video_generate"],
        title: "Video from a description",
        what: "Describe the scene, what moves and how, the camera, the light and the style.",
        examples: [
          { text: "Make a video of a red fox running through fresh snow at dawn, low tracking shot" },
          { text: "A drone flying slowly over the Danish west coast at sunset" },
          { text: "Rain running down a window at night, city lights behind - portrait, for a phone" },
        ],
        tips: ["Describe the motion and the camera (static, slow push-in, pan, orbit, tracking shot).",
          "One shot per clip; for a story, make several and ask it to join them.",
          "At the Effort Extra six frames from across the clip are checked for wrong bodies and things that change "
            + "shape; it is not made again (minutes), but you are told what is wrong and how the prompt could help."],
        needs: ["video.t2v"],
      },
      {
        id: "picture",
        tools: ["video_generate"],
        title: "Make a picture move",
        what: "A picture becomes the first frame - one you attach, or one it has just made.",
        examples: [
          { text: "Make this picture move: the camera slowly pushes in and the leaves sway", attach: "a picture" },
          { text: "Make a picture of a lighthouse in a storm, then turn it into a video with crashing waves" },
        ],
        tips: ["Describe the motion, not what is in the picture - the picture already shows that."],
        needs: ["video.i2v"],
      },
      {
        id: "firstlast",
        tools: ["video_generate"],
        title: "From one picture to another",
        what: "A video that starts on one picture and ends on another.",
        examples: [{ text: "Make a video that goes from the first picture to the second, day turning into night",
          attach: "two pictures" }],
        needs: ["video.flf2v"],
      },
      {
        id: "quality",
        tools: ["video_generate"],
        title: "Length, shape and quality",
        what: "Ask for the length (1-10 seconds), landscape, portrait or square, 720p, and the best quality: several "
          + "times slower than the default - Wan 2.2 5B Turbo hands the clip to the 5B's 20 steps, the 14B models "
          + "run 20 steps instead of 4.",
        examples: [
          { text: "The same video again, 8 seconds long" },
          { text: "The same, but in the best quality" },
          { text: "Make it in 720p" },
        ],
        needs: ["video.t2v"],
      },
      {
        id: "sound",
        tools: ["bash", "music_generate", "sound_generate"],
        title: "Add sound to a video",
        what: "With a music or sound effects model downloaded, it makes the sound and puts it under the video with "
          + "ffmpeg.",
        examples: [
          { text: "Add calm piano music under the video" },
          { text: "Make the sound of waves and put it under the lighthouse video" },
        ],
        needs: ["code"],
      },
    ],
  },
  {
    id: "more",
    title: "3D models and workflows",
    intro: "A 3D model to print, built to measure or made from a picture, and the ComfyUI workflows the owner adds - "
      + "an upscaler, ControlNet, inpainting. Models from a picture and workflows run on the graphics card and take "
      + "minutes.",
    items: [
      {
        id: "print3d",
        title: "A 3D part to measure",
        what: "A box, a bracket, a holder, a sign with your name: the assistant builds it in code as a closed solid in "
          + "millimetres, checks it and shows it from three sides before you print. Say the sizes and the printer.",
        examples: [
          { text: "Make an STL of a box with a lid for my printer: 80 x 60 x 40 mm inside, 2 mm walls" },
          { text: "Make a stand that holds my phone at 65 degrees, as an STL" },
        ],
        tips: ["For a model you found on MakerWorld, Printables or Thingiverse, download the designer's own file there "
          + "- attach it here to have it scaled, split or checked."],
        needs: ["code"],
      },
      {
        id: "editor3d",
        title: "The 3D editor",
        what: "A design beside the chat: boxes, cylinders, cones, spheres, wedges, text and holes on your printer's "
          + "plate - a Bambu Lab P2S unless you choose another. Move, turn and size the parts with the mouse or by the "
          + "numbers; the assistant works on the same design, and its changes show at once. Export a 3MF for Bambu "
          + "Studio.",
        examples: [
          { text: "Make a key tag as a 3D design: 50 x 22 mm, a hole for the ring and my name on top" },
          { text: "Make the walls 2 mm thicker and round the top edges" },
          { text: "Make a snowflake for the Christmas tree as a 3D design, 10 cm across, with a hole to hang it by" },
          { text: "Make a 10 x 10 cm plate with my name on two lines, big and in italics, centred" },
          { text: "Round the box's upright edges by 4 mm and chamfer its top edges 0.6 mm" },
        ],
        how: ["Make 3D model on a new chat opens a new design beside it; 3D at the top of a chat opens a new one or "
          + "one of the chat's. An STL, 3MF or OBJ opens there too, as a design with the mesh in it - to put a hole in "
          + "it or text on it.",
          "The tools are in tabs at the top, as in Office: Insert adds parts and holes; Part has everything for the "
          + "picked part - its name, solid or hole, its size, centre and turn by the numbers, onto the plate, mirror, "
          + "pattern, duplicate and delete; Lines rounds, cuts and resizes its lines; Text - its font and size, bold, "
          + "italic and its lines - opens when a text is added or clicked. A narrow editor folds a tab's groups into "
          + "buttons, each opening its group. Parts, at the left of the view under its bar, lists every part as a "
          + "tree: click one to pick it (Shift: one more), Hide or Show on its row; its title folds it away. A "
          + "group's parts are folded under it - the arrow with their number beside it shows them.",
          "Select (the arrow, at the left over the view) is on to begin with: click a part to pick it - the Part tab "
          + "opens - or click right by one of its lines to pick the line (it lights up as you point at it), and the "
          + "Lines tab opens. Nothing moves. Shift-click picks more - or turn on Select multiple - double-click a part "
          + "inside a group; Ctrl+A picks them all. Move, Turn and Size put handles on what is picked (or G, R and S; "
          + "Q or Esc goes back to Select): Move goes 1 mm at a time - drag the part itself on the plate too - Turn 15° "
          + "at a time. The arrow keys move what is picked 1 mm (Shift: 10). Fit, Top, Front and Right, at the right, "
          + "turn the camera.",
          "A hole cuts the solids beside it. Group parts (Ctrl+G) to keep a hole to them.",
          "Sketch (Insert - on the plate, the front or the right plane, or On a part's face and then click the face; "
          + "or Sketch in a face's Face tab) draws as "
          + "SolidWorks does: Line (click each corner - the first again closes it), Rectangle (two corners) and Circle "
          + "(its middle, then its edge) - or drag from the first point to the next; points snap to whole mm, to "
          + "corners near the pointer and onto a line near it - a face's edge, another part's edge, a side already "
          + "drawn - and a number typed while drawing - a length, width;height or a diameter - with "
          + "Enter makes it exact. The sketch stays flat in front of you, seen square on (no perspective, as in "
          + "SolidWorks: a part's edge is where it falls on the sketch): with Pick a drag moves the view, the middle "
          + "button turns it, the wheel zooms. Pick a shape to change its size or delete it. Dimension (D) sets mm "
          + "as SolidWorks' Smart Dimension: click a line and a box beside it has its length - a circle: its diameter "
          + "- type the mm and Enter (Esc closes it). Or click the shape that moves, then the line it is measured to - "
          + "a side of another shape, the face's edge or an edge of another part as the sketch sees it (the parts' "
          + "corners snap too) - for a distance; a second distance keeps the first, and a "
          + "size set keeps the shape's distances. A distance measures from a circle's edge or a shape's nearest "
          + "corner, or From its middle. Click a dimension to set it again. Extrude and Cut ask how far, in a box "
          + "over the sketch: the view turns so what they make shows - a cut grey - type the mm (a cut: or Through "
          + "all) and Enter, or Esc to go back to drawing; on the plate or a plane a thickness below 0 extrudes "
          + "backwards, behind it. Extrude makes the closed shapes a part that "
          + "thick - a shape inside another is a hole in it - and Cut cuts them into what is there; on a box's face "
          + "they stay on the face. On a part's face what they make is one part with it: a group named as the part "
          + "(a cut cuts that part alone). Either way the view goes to Fit, the whole design. Undo right after Extrude or "
          + "Cut takes the part away and opens the sketch again, as it was - change it and Extrude again; in the "
          + "sketch Undo undoes its own lines, and Redo puts the part back.",
          "Click a box's face in Select and the Face tab opens, as SolidWorks lets you sketch on a face: the spot you "
          + "clicked, so many mm from two of the face's edges - the distances show on the model, and From left, From "
          + "right or Middle and a number move it. Cut hole puts a round or square hole there, through all of the box "
          + "or so deep; Add boss a round or square boss so high; Text here a text. Each stays on the face: move, turn "
          + "or resize the box and it goes with it, the distances kept. Picked, its Part tab has On the face - its "
          + "distances, depth or height, and Free it.",
          "Any part's flat face has a Face tab too - a part made from a sketch, a wedge, a cylinder's ends, an imported "
          + "STL, 3MF or OBJ: click the face in Select - its outline shows - and Sketch draws on that face. Extrude "
          + "stands what you draw out of the face, joined to the part; Cut cuts it into the part, so deep or through "
          + "all. To reach a face underneath, turn the view below the plate with the middle button: from there the "
          + "plate shows only its lines. The parts stay where the face was when you made them - move the part and "
          + "they stay behind (on a box's face they go with the box).",
          "On a face (Part's Arrange, and Text) puts the part on a face you click - a new text asks for its face at once: "
          + "its letters lie on it, upright on a wall, a little into it so the two print as one; a hole text sinks in "
          + "and is cut. On a box's face it stays there, as a part from the Face tab does. Turn (Arrange) turns what "
          + "is picked 90° - stand a flat text up with Tip forward.",
          "Mate (Part, Mates) puts a part against another, as SolidWorks' mates do: click a face of the part that moves "
          + "- a cylinder's or a round hole's round side, for its axis - then the face of the part it goes against. "
          + "Face to face it lands there, the faces on each other (Coincident) - or flush, when they look the same "
          + "way; axis to axis, on the other's axis (Concentric). Add more to fix it further: a lid's bottom on a box's "
          + "top, then its left side flush with the box's, then its front. It moves as little as its mates need, and "
          + "goes with the part of its first mate when that one is moved or turned. The mates menu lists them: any of "
          + "the six faces (the hidden ones too), Apart - so many mm, a Distance - Flip, and Delete; Free it takes "
          + "them all off. One its others leave no room for is not made, and says why. A face can go on the plate: "
          + "click it, then the plate - or On the plate (Mates) stands the part on it with its face looking most down; "
          + "it stays there when it is moved. Click right by an edge of a part, then by an edge of another, and the "
          + "edges go on one line (its front and top flush with the other's, say). The parts list shows each part's "
          + "mates under it, in words - Delete on the line takes one off. A part mated onto another one that is on the "
          + "plate stands there too: mate the lowest part to the plate and the others onto it.",
          "Pattern repeats a part or a group round a point or in a row: one arm of a snowflake becomes six, one hole "
          + "a ring of holes. The assistant can also draw flat outlines of its own - stars, leaves, letters' shapes.",
          "Lines works on a part's own lines, picked first: click one on the model - Pick lines to pick several - or "
          + "Top, Bottom, Vertical or All. Then Fillet, Chamfer or Take off, the size beside them; a picked line that "
          + "has one shows its size, and a new size resizes it. Resize, with one line picked, opens a box by the line: "
          + "type how long it should be - a rim: how wide - and Enter makes it so (its part keeps its bottom where it "
          + "was). A cylinder's rims, a wedge's slope and an outline's corners too.",
          "A hole's lines are where it cut: click a line inside a pocket - an upright corner, the edge round its floor - "
          + "and Fillet or Chamfer it to round the pocket inside. The rim of an opening stays sharp for now: a hole "
          + "rounded there would leave a lip.",
          "Text comes in sixteen fonts - sans, condensed, geometric, rounded, serif, classic, script, handwriting, "
          + "marker, stencil, comic, western, blackletter, futuristic, pixel and mono - each named in its own letters "
          + "in the Font box; bold or italic, its lines centred, left or right. Size sets how tall its capitals are; "
          + "Spacing and Lines move letters and lines apart. Cut through a plate, the stencil font keeps the middles of "
          + "its letters.",
          "Letters apart makes a text one part per letter, each just where it was: click one to make it bigger, move "
          + "it or turn it - or pick several and change them together.",
          "Send to chat puts a spot on the model into your message - click it - so you can say what should change "
          + "there.",
          "Export downloads a 3MF or an STL, or saves it beside the design. The printer is chosen at the bottom, where "
          + "the size is."],
        tips: ["While the editor is open, the design goes with every message: the assistant sees it as it is now.",
          "In a person's chats the design is one of the chat's files on that device; the assistant works on it where "
          + "the owner lets that person run code (Settings, People), and what it changes shows when its answer is done.",
          "Ctrl+Z undoes your changes and the assistant's."],
      },
      {
        id: "model3d",
        tools: ["model3d_generate"],
        title: "A 3D model to print",
        what: "From one picture of a thing: an STL in millimetres, standing on the bed, ready for the slicer - and a "
          + "picture of it from three sides to check first. Say how big it should be: a picture has no scale.",
        examples: [
          { text: "Make a 3D model of this for my printer, 8 cm tall", attach: "a picture" },
          { text: "Make a picture of a small dragon figurine on a white background, then a 3D model of it, 6 cm long" },
        ],
        tips: ["One thing on a plain background works best; the background is cut away.",
          "What the picture does not show - the back - is guessed. Check the views before printing."],
        needs: ["model3d"],
      },
      {
        id: "workflows",
        tools: ["workflow_run"],
        owner: true,
        title: "Your own ComfyUI workflows",
        what: "Workflows added under Settings, Models, Workflows, run by name with what you give them - a picture, a "
          + "prompt, a size. Their pictures, videos and sound are saved in the chat.",
        examples: [
          { text: "Use the upscaler workflow on this picture", attach: "a picture" },
          { text: "Run the ControlNet workflow with this pose: a knight in armour, oil painting", attach: "a picture" },
        ],
        tips: ["Settings says what each workflow needs and lets you choose what the assistant may set."],
        needs: ["workflows"],
      },
      {
        id: "movies",
        title: "Short films, shot by shot",
        what: "Movies in the menu: a series keeps its look (the picture model, a style LoRA), its cast (each "
          + "character with their LoRA, sheet and voice), its sets and its theme music. An episode goes from what "
          + "happens to a storyboard, keyframes, clips, its sound and the cut - and stops at each stage for you. "
          + "Everyone on the Hub has series of their own.",
        how: [
          "Make a series - give it a name and choose its style (cartoon or photo-real) and format (portrait for "
            + "reels, landscape or square); the Look tab changes them later. Add the cast and the sets, and make each "
            + "one's picture - choose the best. A character from Characters brings its LoRA and its sheet along.",
          "Give each character a voice: one of the speech model's, or a clip of a real voice (5-20 seconds of one "
            + "person speaking). With VoxCPM2 as the series' voice model (Look), describe each voice in words - "
            + "gender, age, character - and Produce Now under it; each line then gets a mood. The theme music is made "
            + "on the Look tab.",
          "Add an episode: say what happens, and the chat model writes the storyboard. Change the shots, then Approve.",
          "Make the keyframes: pictures to choose from for each shot. A shot with one character gets that character's "
            + "LoRA; a shot with several - or one without a LoRA yet - is combined from the set's picture and their "
            + "sheets, so the character looks as on its sheet.",
          "Make the clips from the chosen keyframes and keep the good ones; speak the lines and make the effects.",
          "A talking shot moves the speaker's lips with their lines (it needs Wan 2.2 14B speech to video, Settings -> "
            + "Models): tick Talking shot on the shot, speak its lines, then make its clip. The speaker stays in one "
            + "place - for a walk or a wide shot, leave it off: the line is heard over the clip.",
          "The cut (step 6): the film with each line at its time, speech bubbles or captions, the theme under it and "
            + "an end card - then download it. How it is cut, and the film, are on the tab The cut.",
        ],
        tips: ["The shots are tabs under the six steps, one shot at a time; each tab's lamp is green when its "
            + "keyframe, kept clip and sound are all there, and blinks while it is being worked on.",
          "Each shot's tab has its sound at the bottom, step by step: 1 the voices of who speaks in it, 2 its lines "
            + "(who says what, their moods, each take), 3 what is heard and its effect.",
          "Produce Now at a shot's keyframe, a sheet or a set makes new pictures in place of the ones not chosen - the "
            + "chosen one stays until you choose another.",
          "Every button that sets the Hub to work says Produce Now, with the Hub's logo. Right under it: how far it "
            + "has come while it works - the button is grey meanwhile - or why it is grey: what has to come first.",
          "A change marks only what depends on it as made before a change - make it again, or keep it as it is.",
          "You can leave while it works: it goes on, and the page shows where it is when you come back.",
          "Export for troubleshooting, at the top of an episode: a ZIP with everything about it - its shots, lines, "
            + "clips, the film, the settings and ComfyUI's log - to send when something comes out wrong.",
          "A line starts by itself just after the one before; set its time on the shot when it should wait.",
          "The theme gets quieter by itself while someone speaks.",
          "With the speech-to-video model downloaded the storyboard marks the shots where someone speaks facing the "
            + "camera. A talking clip is made at 16 frames a second, in pieces of about five seconds that follow on."],
        needs: ["images.generate"],
      },
      {
        id: "characters",
        title: "A character with its own LoRA",
        what: "Movies, Characters: a figure - a person, an animal, a nisse - made once and used in any series, with a "
          + "LoRA of its own so it keeps one face from shot to shot. Shared characters can be used by everyone on the "
          + "Hub.",
        how: [
          "Describe it and make four pictures - or add pictures of your own (up to four, half good ones too) and use one "
            + "as it is or make four clean ones from them - and choose the anchor: everything after it is made from "
            + "that one picture.",
          "Its voice: in words - VoxCPM2 makes it once - or a real voice from a clip. It speaks in it in "
            + "every series it is in; how each line is said, its mood, is set in the shot.",
          "The pictures (Produce Now): 24 of the same character from the anchor - turned round, up close with expressions, "
            + "in poses, places and light. Check them: the chat model drops those that are not the same character. "
            + "Keep, drop or make again what you like.",
          "Train the LoRA (Produce Now) from the kept pictures (10 at least, 20 or more is better). The admin's starts at once; "
            + "anyone else's waits for the admin, who starts it now or tonight - a training holds the graphics card "
            + "for an hour or more.",
          "Choose a checkpoint by its sample pictures: it becomes the character's LoRA. Then add the character to a "
            + "series' cast.",
        ],
        tips: ["A character made from a photo of a real person starts private - share it only if that person is happy "
          + "with it.", "A new anchor makes the pictures from the one before out of date: make them again."],
        needs: ["images.edit"],
      },
      {
        id: "personas",
        tools: ["remember", "post_draft"],
        owner: true,
        title: "Someone to chat with",
        what: "Personas in the menu: a character who answers as themselves instead of the assistant - a runner who "
          + "coaches you, a home cook, a grumpy old sailor. You say who they are and how they talk; they can have a "
          + "picture and a voice, and they remember what you tell them from one chat to the next.",
        how: [
          "Make a persona, give them a name and say who they are: their personality, how they talk, a few lines in "
            + "their voice, a greeting. Choose their language and model.",
          "Make portraits (Produce Now) from how they look (with a LoRA if you have one), or use a picture of your own.",
          "Give them a voice - one of the speech model's, or a clip of a real voice - and Hear it.",
          "Chat with them: every chat starts from their notes about you and the titles of your last chats.",
          "Give them tasks (the Tasks tab): \"Mondays at 19:00: a post about your week's training, with a picture of "
            + "you\". At that time they write the post in their voice, make the picture or video - with their LoRA "
            + "when they are in it - and hand it in. The posts wait for you: Posts to review on the Personas page.",
          "Post to Instagram (the Posts tab): once, make an app at developers.facebook.com with the use case "
            + "Manage messaging & content on Instagram. A new app has Unified login: give it a business portfolio, "
            + "create a configuration under API setup with Unified login with the return address the Posts tab shows, "
            + "and give the Hub the app's ID and secret and the configuration's ID. Then Connect Instagram and choose "
            + "the persona's account (a professional one): Approve and post puts a post there.",
        ],
        tips: ["Their notes are on the Memory tab: read and correct what they remember.",
          "The web and pictures are off until you turn them on - a persona has only what you give them.",
          "With Check pictures on, each of their pictures is looked at before you get it - an extra hand, things grown "
            + "together - and one with a serious mistake is made again; what was found shows under the picture.",
          "With Read the answers aloud, each answer is spoken as it comes; else the speaker under an answer reads it.",
          "Nothing is posted without you: approve a post, change its text, copy it and download its picture or video "
            + "- or Discard it and press Another for a new one. Approve and post (Instagram connected) posts it at once.",
          "Instagram fetches the pictures from the Hub's address on the internet, so that address must be reachable; "
            + "Instagram's API cannot delete a post - that is done in Instagram.",
          "A task's time missed while the Hub was off is made up for within six hours, else left out."],
      },
    ],
  },
  {
    id: "code",
    title: "Code and programs",
    intro: "The assistant runs code in a sandbox: Python (with numpy, pandas, matplotlib and more), Node.js, bash, "
      + "git, ffmpeg, ImageMagick and the .NET 10 SDK. The sandbox can reach the internet but not your home "
      + "network, and it works in the chat's or project's folder.",
    items: [
      {
        id: "run",
        tools: ["bash"],
        title: "Write and run code",
        what: "Scripts it writes, runs and fixes until they work - also for sums that need to be exact.",
        examples: [
          { text: "Write a Python script that renames my photos by the date they were taken, and run it on the folder" },
          { text: "What is the monthly payment on a loan of 2.5 million at 4 % over 30 years? Work it out with code" },
          { text: "List the files in this folder over 10 MB, biggest first" },
        ],
        tips: ["It installs what it needs (pip, npm). When the internet asks first, code that goes online asks too.",
          "A command has a time limit - Settings, Assistant, Sandbox."],
        needs: ["code"],
      },
      {
        id: "charts",
        tools: ["bash"],
        title: "Charts and analysis",
        what: "Numbers in, charts and answers out.",
        examples: [
          { text: "Plot the temperatures in this CSV per day, with a 7-day average", attach: "a CSV" },
          { text: "Find the errors in this log file and count them per hour", attach: "a log file" },
        ],
        needs: ["code"],
      },
      {
        id: "apps",
        tools: ["artifact", "write_file"],
        title: "Small apps and web pages",
        what: "Single-page apps open beside the chat as artifacts; bigger ones become files in the folder.",
        examples: [
          { text: "Build a small web app for the kids' chores with points per week" },
          { text: "Make a countdown to Christmas as a React component" },
          { text: "Make a simple game where you catch falling snowflakes" },
        ],
      },
      {
        id: "web",
        tools: ["web_app"],
        title: "Try web pages and browser games",
        what: "It opens a page or game from the folder in a browser in the sandbox, clicks, types and plays it, and "
          + "sees screenshots, the console and any errors - so it finds and fixes what is broken before you try it.",
        examples: [
          { text: "Make a browser game where you steer a snake with the arrow keys. Play it yourself and fix what does not work" },
          { text: "Open index.html in this project, click through every menu and tell me what is broken" },
          { text: "Check how my page looks on a phone (390x844)" },
        ],
        tips: ["While the internet asks first, the page gets only its own files: fonts or scripts from the web are "
          + "left out, and it says so."],
        needs: ["browser"],
        owner: true,
      },
      {
        id: "projects",
        tools: ["bash", "edit_file"],
        title: "Work on a code project",
        what: "In a project it reads the code, changes it, runs the tests and explains what it did; the project's "
          + "history keeps every change.",
        examples: [
          { text: "Add tests for parser.py and run them" },
          { text: "The build fails - find out why and fix it" },
          { text: "Explain how this project is put together, file by file" },
        ],
        needs: ["code"],
        owner: true,
      },
      {
        id: "review",
        title: "Checked by another model",
        what: "When a turn has made or changed code, pages or documents, another model checks the work before the "
          + "turn ends - in a fresh context, the way you would use it: it runs the program, opens the page or plays "
          + "the game, and reports. With problems, the model that did the work goes on from the report.",
        how: ["The review shows in the answer as Independent review; open it for its steps and its report.",
          "It has 24 steps and a time limit - 15 minutes unless the owner changes it; near the end it is asked to "
          + "finish, so it always ends with a report and a verdict.",
          "It runs at the Effort Extra (the chip under the message box; the default for projects). The owner "
          + "chooses who checks and for how long under Settings, Assistant."],
        tips: ["By default the model a stuck turn is handed over to checks: another model sees other mistakes."],
        needs: ["code"],
        owner: true,
      },
      {
        id: "notes-file",
        title: "Notes in NOTES.md",
        what: "Long work keeps its notes in NOTES.md in the chat's or the project's folder: what was checked, apart "
          + "from what is still a guess, and what comes next. The next chat - continued, or another one in the "
          + "project - starts from that file.",
        how: ["The Hub writes the chat's notes into it when the chat is condensed or continued in a new chat - until "
          + "you or the assistant change the file; then it is yours, and the Hub leaves it as it is.",
          "In long work the assistant is reminded to write it, and the answer says so.",
          "Open it, or correct it, under Files. Settings, Assistant turns it off."],
        tips: ["Ask for it any time: \"Write what you have found in NOTES.md\"."],
        owner: true,
      },
      {
        id: "windows",
        tools: ["windows_app"],
        title: "C# and Windows programs",
        what: "It builds C# with .NET 10 - also Windows Forms and WPF - and runs Windows programs on a virtual "
          + "screen: it sees screenshots, clicks and types, and tells you what happened.",
        examples: [
          { text: "Make a Windows Forms app that converts Celsius to Fahrenheit, run it and show me a screenshot" },
          { text: "Start the program in this project, click Start and tell me what happens" },
        ],
        needs: ["windows"],
        owner: true,
      },
      {
        id: "git",
        tools: ["git_clone", "git_fetch", "git_push"],
        title: "Work on a git repository",
        what: "With a token for your git server - GitHub, or your own Forgejo - it clones a repository, a private one "
          + "too, works on it with git in the sandbox, pushes a branch of its own and opens a pull request for you to "
          + "review and merge. It never pushes to the repository's default branch, and asks before it pushes, showing "
          + "the commits and the files. The token stays on the Hub: code in the sandbox never sees it.",
        examples: [
          { text: "Clone my-name/my-game, make the jump a little higher on a new branch, and open a pull request" },
          { text: "Get what is new in my-name/my-game and tell me what changed on main" },
        ],
        tips: ["Give it a token that reaches only the repositories it may work on. On Forgejo: repository Read and "
          + "write, and user Read.", "It runs the repository's tests in the sandbox before it pushes when you ask it "
          + "to - Node.js 24, Python and .NET are there."],
        needs: ["git"],
        owner: true,
      },
      {
        id: "mcp",
        title: "Tools from MCP servers",
        what: "Servers added under Settings, MCP servers give it more tools, which it looks up when it needs them.",
        examples: [
          { text: "Which tools do you have from the MCP servers, and what can they do?" },
          { text: "Look up on MDN which browsers support the Popover API" },
          { text: "Use Context7 to find how three.js InstancedMesh is updated each frame" },
        ],
        tips: ["Settings, MCP servers suggests a few servers that work with the Hub, added with one click: MDN, "
          + "Context7, Microsoft Learn, DeepWiki and Hugging Face.", "For any other server, Paste a configuration "
          + "takes what its page gives - the JSON for Claude Desktop, Cursor or VS Code, a claude mcp add command or "
          + "its URL - and asks for the key it needs."],
        needs: ["mcp"],
        owner: true,
      },
    ],
  },
  {
    id: "memory",
    title: "Memory and skills",
    memberTitle: "Skills",
    intro: "What the assistant knows about you across chats, and skills: instructions for particular kinds of work, "
      + "which you make with the assistant, share with the family and choose for a chat.",
    items: [
      {
        id: "remember",
        tools: ["memory"],
        title: "Remember things",
        what: "It keeps short notes about you and your projects and reads them when they help. Settings, Memory shows "
          + "and edits them.",
        examples: [
          { text: "Remember that I prefer short answers in Danish" },
          { text: "What do you remember about the hockey club?" },
          { text: "Forget the note about my old address" },
        ],
        owner: true,
      },
      {
        id: "skills-make",
        tools: ["skill_propose"],
        title: "Make a skill",
        what: "A skill is a set of instructions, with the knowledge that goes with them, for one kind of task: "
          + "answering from a manual, a house style, a report done your way. Give the assistant your material - PDF, "
          + "Word, Excel, PowerPoint, notes - and say what the skill should do: it writes the skill in the format "
          + "Claude uses, tries it, and shows a card. Add skill on the card puts it among your skills.",
        examples: [
          { text: "Make a skill from this manual that answers questions about the machine's error codes",
            attach: "the manual (PDF)", skills: [SKILL_MAKER] },
          { text: "Make a skill that writes our monthly report the way this one does", attach: "a report (Word)",
            skills: [SKILL_MAKER] },
          { text: "Make a skill that checks a budget against the rules in this sheet", attach: "the sheet (Excel)",
            skills: [SKILL_MAKER] },
        ],
        how: ["The Skills page in the sidebar: New skill opens a chat with the skill maker chosen.",
          "In a chat: the Skills button by the message box, Make a skill."],
        tips: ["Say what a good result looks like - the answer, the file, the format - and the skill will aim for it."],
      },
      {
        id: "skills-use",
        tools: ["skill"],
        title: "Use a skill",
        what: "A skill is used only in the chats you choose it for - nothing is picked on its own. The assistant then "
          + "follows it, and reads its files when it needs them.",
        how: ["Type / in the message box and the skill's name, or press the Skills button by the message box.",
          "A skill with fixed questions shows them on a card above the message box when you choose it: pick the "
            + "answers, add a picture if it needs one, and send - no text needed. The answers stay for the next "
            + "messages; Change gives the card back.",
          "A project's skills (its page, Settings) are used in all the project's chats."],
        tips: ["Two or three skills at a time are plenty: each one takes room in what the assistant reads."],
      },
      {
        id: "skills-share",
        title: "Share, improve and bring skills",
        what: "Your skills are yours until you share them with the family; then everyone can choose them, and they "
          + "see who made them. Skills from Claude come in as they are, and yours go to Claude the same way.",
        how: ["The Skills page: Share with the family, Improve (a chat with the skill maker and the skill), "
          + "Download (a .zip Claude takes), Import (a .zip, .skill or SKILL.md, e.g. from Claude), Delete."],
      },
      {
        id: "instructions",
        title: "Instructions for a project",
        what: "A project's instructions (its page, Settings) are followed in every chat in it: who it is for, how "
          + "answers should look, what to keep in mind.",
        owner: true,
      },
    ],
  },
  {
    id: "hub",
    title: "The Hub",
    intro: "Around the chat: the card, the queue, people and apps.",
    items: [
      {
        id: "queue",
        title: "The card and the queue",
        what: "One job uses the graphics card at a time. The plate at the bottom of the sidebar shows what is on it, "
          + "and the queue who waits; a picture, a sound or a video takes the card for a while, then the chat model "
          + "comes back.",
        how: ["Click the plate to see the queue and stop your own jobs."],
      },
      {
        id: "costs",
        title: "What it costs",
        what: "Each answer says under it how much energy the card used for it and what that cost - the card's own "
          + "power reading at the Hub's electricity price (3 kr per kWh unless changed). A chat's ⋯ menu adds its "
          + "answers up.",
        how: ["Under an answer: its time, tokens, energy and cost.", "A chat's total: the ⋯ menu at the top."],
      },
      {
        id: "usage",
        title: "Who used how much",
        what: "Settings, Usage shows, for today, this month or all time, what you, each person, each app and the "
          + "tests used: answers, tokens, time on the card, energy and cost - and what the card drew while idle. A "
          + "project's page shows its total. The electricity price and the rest of the PC's watts are set there.",
        owner: true,
      },
      {
        id: "people",
        title: "People in the household",
        what: "Settings, People adds family members: the same chat with their own login, at home or also away. "
          + "Their chats are kept on their own device, and code is off unless you allow it.",
        owner: true,
      },
      {
        id: "apps",
        title: "Phone page and other apps",
        what: "The chat page for phones is at /chat. Other apps (Open WebUI, scripts, editors) use the Hub's models "
          + "with a key from Settings, Apps and keys - in the Ollama, OpenAI and Anthropic formats.",
        owner: true,
      },
      {
        id: "trouble",
        title: "When something goes wrong",
        what: "Export the chat for troubleshooting (the ⋯ menu) and send the ZIP. Settings, System shows the "
          + "services, the card's memory and the logs - the model server's and ComfyUI's, which pictures, sound and "
          + "video go through; its Download has all of it, to send along.",
        owner: true,
      },
      {
        id: "tests",
        title: "Test what the assistant can do",
        what: "Settings, Tests gives the assistant hard tasks in every area - a logic puzzle, a sales file, a manual, "
          + "a poster, speech, music, a video, Python and C# - each as a real chat on this Hub. What a machine can "
          + "check is checked; Export makes a ZIP with the answers, the files and each chat's troubleshooting export.",
        how: ["Choose the chat model and the tests, then Run. Your own chats go first in the queue meanwhile.",
          "Run it again after an update or with another model, and compare.",
          "Delete a run to remove its chats and files."],
        owner: true,
      },
    ],
  },
];

/** The items a reader sees: a person's chats have no projects, memory, libraries or Windows programs. */
export function visible(item: HelpItem, member: boolean): boolean {
  return member ? !item.owner : !item.member;
}

/** Words to search for: the title, the text and the examples. */
export function searchText(item: HelpItem): string {
  return [item.title, item.what, ...(item.examples ?? []).map((e) => e.text), ...(item.how ?? []),
    ...(item.tips ?? [])].join(" ").toLowerCase();
}
