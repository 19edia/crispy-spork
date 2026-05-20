import logging
import os
import asyncio
import uvicorn
import json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, CallbackQueryHandler, filters
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from contextlib import asynccontextmanager
from supabase import create_client, Client

# Configurar o logging para monitorar o comportamento do sistema
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Carrega variáveis de ambiente de um arquivo .env (útil para testes locais)
load_dotenv()

# --- Configurações do Jogo ---
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Inicializa o cliente Supabase
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None

CLASSES = [
    "Guerreiro ⚔️", "Mago 🧙", "Arqueiro 🏹", "Ladino 🗡️",
    "Paladino 🛡️", "Druida 🌿", "Necromante 💀", "Bardo 🪕"
]
GENDERS = ["Masculino ♂️", "Feminino ♀️", "Não-binário ⚧️"]

CLASS_LORE = {
    "Guerreiro ⚔️": "A Magia de Sangue corre em suas veias. Você sente seus músculos pulsarem com uma fúria ancestral, permitindo que você ignore a dor e esmague armaduras com as mãos nuas.",
    "Mago 🧙": "O Arcanismo Puro se manifesta como chamas azuis ao seu redor. O conhecimento de eras passadas invade sua mente, permitindo que você dobre a realidade à sua vontade.",
    "Arqueiro 🏹": "Suas flechas agora carregam o Encantamento do Vento. Você percebe que pode ouvir o sussurro da brisa, guiando seus projéteis para pontos vitais ocultos.",
    "Ladino 🗡️": "As Sombras se tornam suas aliadas. Você aprende a arte de se tornar um com a escuridão, onde o veneno em suas lâminas brilha com uma luz gélida.",
    "Paladino 🛡️": "A Luz Divina emana de sua alma. Você se torna um farol de esperança, capaz de curar feridas graves e punir o mal com o fogo do julgamento.",
    "Druida 🌿": "As Forças da Natureza atendem ao seu comando. Você sente a vida das florestas no corpo, permitindo que você mude de forma e conjure raízes colossais.",
    "Necromante 💀": "As Artes das Trevas não o assustam. Você descobre que a morte é apenas o começo, ganhando o poder de erguer servos leais e drenar a vida inimiga.",
    "Bardo 🪕": "Suas Melodias Místicas alteram o destino. Ao tocar a primeira nota, a música pode curar corações ou despedaçar a mente de exércitos inteiros."
}

# URLs de Banners (Substitua pelos seus links de PNG reais)
BANNER_MENU = "Gemini_Generated_Image_231x1w231x1w231x (1).png"
BANNER_CAP1 = "menu.jpg"
BANNER_JUMP = "fuga.png"
BANNER_VILLAGE = "vila.png"
BANNER_SLIME = "slime.png"
BANNER_LADY = "velhinha.png"
BANNER_INN = "estalagem.png"

# --- Persistência Simples ---
def get_player_data(user_id):
    if not supabase: return None
    try:
        response = supabase.table("players").select("data").eq("user_id", str(user_id)).execute()
        return response.data[0]["data"] if response.data else None
    except Exception as e:
        logger.error(f"Erro ao buscar jogador {user_id}: {e}")
        return None

def load_players():
    if not supabase: return {}
    try:
        response = supabase.table("players").select("*").execute()
        return {row["user_id"]: row["data"] for row in response.data}
    except Exception as e:
        logger.error(f"Erro ao carregar ranking/jogadores: {e}")
        return {}

def save_player(user_id, data):
    if not supabase: return
    try:
        supabase.table("players").upsert({"user_id": str(user_id), "data": data}).execute()
    except Exception as e:
        logger.error(f"Erro ao salvar jogador {user_id}: {e}")

# --- Lógica Central do Jogo ---
def get_game_response(text: str, user_name: str) -> str:
    text = text.lower().strip()
    
    if text == "/start":
        return f"⚔️ Bem-vindo ao Reino, {user_name}!"
    elif text == "/ping":
        return "Pong! 🏓 O servidor está rodando perfeitamente."
    elif text == "/help":
        return "📜 <b>Comandos:</b>\n/start - Iniciar\n/help - Ajuda\n/ping - Status"
    return f"Você disse: '{text}'. O mestre da guilda ainda está treinando os comandos de combate!"

# --- Handlers do Telegram ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    user_id = str(user.id)

    if get_player_data(user_id):
        await show_main_menu(update, context)
    else:
        await update.message.reply_html(
            f"Olá {user.first_name}! Vejo que você é novo por aqui.\n\n"
            "Para começar sua jornada, primeiro me diga: <b>Qual será o nome do seu herói?</b>"
        )
        context.user_data['registering'] = 'waiting_name'

async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = str(update.effective_user.id)
    p = get_player_data(user_id)

    caption = (
        f"🏰 <b>MENU PRINCIPAL</b>\n\n"
        f"👤 <b>Herói:</b> {p['name']}\n"
        f"⚧ <b>Gênero:</b> {p['gender']}\n"
        f"🔰 <b>Classe:</b> {p['class']}\n"
        f"📈 <b>Nível:</b> {p['level']} | 💰 <b>Ouro:</b> {p['gold']}\n\n"
        f"<i>O que deseja fazer agora, {p['name']}?</i>"
    )
    
    keyboard = [
        [InlineKeyboardButton("📖 Começar História", callback_data="start_story")],
        [InlineKeyboardButton("🎒 Inventário", callback_data="inv"), InlineKeyboardButton("🏆 Ranking", callback_data="rank")]
    ]
    
    # Lógica de Admin
    if ADMIN_USERNAME and update.effective_user.username == ADMIN_USERNAME:
        # Garante a melhor espada no inventário
        best_sword = {"nome": "Excalibur Alpha", "efeito": "+999 ATK"}
        if best_sword not in p.get("inventory", []):
            if "inventory" not in p: p["inventory"] = []
            p["inventory"].append(best_sword)
            save_player(user_id, p)
        
        keyboard.append([InlineKeyboardButton("🛡️ Painel Admin", callback_data="admin_panel")])

    if update.message:
        await update.message.reply_photo(photo=BANNER_MENU, caption=caption, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    else:
        await update.callback_query.message.edit_media(
            media=InputMediaPhoto(media=open(BANNER_MENU, 'rb'), caption=caption, parse_mode="HTML"),
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = str(update.effective_user.id)
    state = context.user_data.get('registering')

    if state == 'waiting_name':
        hero_name = update.message.text
        context.user_data['temp_name'] = hero_name
        context.user_data['registering'] = 'choosing_class'

        keyboard = []
        # Cria botões em 2 colunas
        for i in range(0, len(CLASSES), 2):
            row = [
                InlineKeyboardButton(CLASSES[i], callback_data=CLASSES[i]),
                InlineKeyboardButton(CLASSES[i+1], callback_data=CLASSES[i+1])
            ]
            keyboard.append(row)
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            f"Belo nome, {hero_name}! Agora, escolha sua classe:",
            reply_markup=reply_markup
        )
    else:
        # Se não estiver registrando, usa a lógica normal de resposta
        response = get_game_response(update.message.text, update.effective_user.first_name)
        await update.message.reply_html(response)

async def class_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data in CLASSES:
        context.user_data['temp_class'] = data
        context.user_data['registering'] = 'choosing_gender'
        
        # Cria uma tabela (grid) para escolha de gênero
        keyboard = [
            [InlineKeyboardButton(GENDERS[0], callback_data=f"gender_{GENDERS[0]}"), InlineKeyboardButton(GENDERS[1], callback_data=f"gender_{GENDERS[1]}")],
            [InlineKeyboardButton(GENDERS[2], callback_data=f"gender_{GENDERS[2]}")]
        ]
        await query.edit_message_text(
            text=f"Ótima escolha! Agora, qual o gênero do seu herói?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    elif data.startswith("gender_"):
        gender = data.split("_")[1]
        await finish_registration(update, context, gender)

    elif data == "start_story":
        await start_chapter_1(update, context)

    elif data.startswith("magic_"):
        choice = data.split("_")[1]
        await magic_result(update, context, choice == "yes")

    elif data == "back_menu":
        await show_main_menu(update, context)

    elif data == "jump_out":
        await jump_window(update, context)

    elif data == "see_village":
        await see_village(update, context)

    elif data == "slime_fight":
        await fight_slime(update, context)

    elif data == "meet_old_lady":
        await meet_old_lady(update, context)

    elif data == "enter_inn":
        await enter_inn(update, context)

    elif data == "get_food":
        await get_food(update, context)

    elif data == "inv":
        await show_inventory(update, context)

    elif data == "admin_panel":
        await show_admin_panel(update, context)

async def finish_registration(update: Update, context: ContextTypes.DEFAULT_TYPE, gender: str) -> None:
    query = update.callback_query
    user_id = update.effective_user.id
    hero_name = context.user_data.get('temp_name')
    hero_class = context.user_data.get('temp_class')

    player_data = {
        "name": hero_name,
        "class": hero_class,
        "gender": gender,
        "level": 1,
        "xp": 0,
        "gold": 10,
        "inventory": [],
        "telegram_name": update.effective_user.username
    }
    save_player(user_id, player_data)
    context.user_data['registering'] = None
    await show_main_menu(update, context)

async def start_chapter_1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user_id = str(update.effective_user.id)
    p = get_player_data(user_id)

    text = (
        "🌅 <b>CAPÍTULO 1: O Despertar</b>\n\n"
        "Você acorda sentindo o chão frio de pedra. Sua cabeça lateja. Ao abrir os olhos, percebe que está em uma cela úmida.\n\n"
        "De repente, um homem robusto com uma armadura gasta chuta as grades e grita:\n"
        "<i>— Levanta mano! O rei não paga por prisioneiros dorminhocos!</i>\n\n"
        f"Ele olha para você com desconfiança e continua:\n"
        f"— Você tem um olhar diferente... Me diga, {p['name']}, você quer aprender a despertar a <b>{p['class'].split()[0]} Magia</b> que corre no seu sangue?"
    )
    
    keyboard = [
        [InlineKeyboardButton("✅ Sim", callback_data="magic_yes"), InlineKeyboardButton("❌ Não", callback_data="magic_no")]
    ]
    await query.message.edit_media(
        media=InputMediaPhoto(media=open(BANNER_CAP1, 'rb'), caption=text, parse_mode="HTML"),
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def magic_result(update: Update, context: ContextTypes.DEFAULT_TYPE, accepted: bool) -> None:
    query = update.callback_query
    user_id = str(update.effective_user.id)
    p = get_player_data(user_id)

    if accepted:
        lore = CLASS_LORE.get(p['class'], "Sua alma brilha com um poder desconhecido.")
        msg = f"✨ <b>O DESPERTAR</b>\n\n{lore}\n\nO homem sorri de canto: <i>— Sabia que você era especial. Prepare-se, nossa jornada começou.</i>"
    else:
        msg = "🌑 <b>A RECUSA</b>\n\nVocê decide ignorar o chamado. O homem dá de ombros e sai batendo a porta: <i>— Que desperdício de potencial... Fique aí então.</i>"

    keyboard = [[InlineKeyboardButton("🪟 Pular Janela", callback_data="jump_out")]]
    await query.message.edit_caption(
        caption=msg,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )

async def jump_window(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    text = (
        "🪟 <b>A Fuga</b>\n\n"
        "Sem tempo a perder, você corre em direção à pequena janela da cela. "
        "Com um salto desesperado, você se joga para fora! O vento corta seu rosto antes de você atingir um monte de feno lá embaixo.\n\n"
        "Você está livre! Mas precisa se apressar."
    )
    keyboard = [[InlineKeyboardButton("🚶 Seguir Caminho", callback_data="see_village")]]
    await query.message.edit_media(
        media=InputMediaPhoto(media=open(BANNER_JUMP, 'rb'), caption=text, parse_mode="HTML"),
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def see_village(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    text = (
        "🏘️ <b>Vila à Vista</b>\n\n"
        "Após caminhar por alguns minutos entre as árvores, você chega ao topo de uma colina. "
        "Ao longe, a fumaça das chaminés revela uma vila pacífica. Parece ser o lugar seguro que você procurava."
    )
    keyboard = [[InlineKeyboardButton("👣 Continuar", callback_data="slime_fight")]]
    await query.message.edit_media(
        media=InputMediaPhoto(media=open(BANNER_VILLAGE, 'rb'), caption=text, parse_mode="HTML"),
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def fight_slime(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    text = (
        "🦠 <b>Encontro Inesperado</b>\n\n"
        "De repente, um Slime gelatinoso e verde pula do mato bloqueando seu caminho!\n\n"
        "Instintivamente, você se prepara. Com um movimento rápido, você golpeia a criatura, que se desfaz em uma poça inofensiva.\n\n"
        "O caminho agora está limpo para você finalmente entrar na vila."
    )
    keyboard = [[InlineKeyboardButton("🏰 Entrar na Vila", callback_data="meet_old_lady")]]
    await query.message.edit_media(
        media=InputMediaPhoto(media=open(BANNER_SLIME, 'rb'), caption=text, parse_mode="HTML"),
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def meet_old_lady(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    text = (
        "👵 <b>Uma Oferta Generosa</b>\n\n"
        "Assim que você cruza os portões da vila, uma velhinha de olhar bondoso se aproxima:\n\n"
        "<i>— Olá, jovem viajante! Você parece exausto. Ofereço hospedagem segura por 3 dias em minha estalagem!</i>\n\n"
        "O Mago da guilda, que observava de longe, acena e entrega algumas moedas de ouro para a senhora, pagando sua estadia."
    )
    keyboard = [[InlineKeyboardButton("🚪 Entrar na Estalagem", callback_data="enter_inn")]]
    await query.message.edit_media(
        media=InputMediaPhoto(media=open(BANNER_LADY, 'rb'), caption=text, parse_mode="HTML"),
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def enter_inn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    text = (
        "🏡 <b>O Interior Aconchegante</b>\n\n"
        "Ao entrar, o calor da lareira te abraça. O lugar é extremamente aconchegante, com uma mesa de madeira farta e comida recém-preparada exalando um aroma delicioso.\n\n"
        "A velhinha sorri enquanto começa a organizar alguns mantimentos para você."
    )
    keyboard = [[InlineKeyboardButton("🥣 Aceitar Comida", callback_data="get_food")]]
    await query.message.edit_media(
        media=InputMediaPhoto(media=open(BANNER_INN, 'rb'), caption=text, parse_mode="HTML"),
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def get_food(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user_id = str(update.effective_user.id)
    p = get_player_data(user_id)

    # Adiciona o item ao inventário se ainda não existir
    novo_item = {"nome": "Ensopado aconchegante", "efeito": "+50 HP"}
    if "inventory" not in p:
        p["inventory"] = []
    
    if novo_item not in p["inventory"]:
        p["inventory"].append(novo_item)
        save_player(user_id, p)

    text = (
        "🎒 <b>Novo Item Adicionado!</b>\n\n"
        "A velhinha coloca um pote fumegante em sua bolsa:\n\n"
        "<i>— Coma isto quando estiver ferido, meu jovem. Vai te revigorar instantaneamente!</i>\n\n"
        "✨ Você recebeu: <b>Ensopado aconchegante</b> (+50 HP)"
    )
    
    keyboard = [[InlineKeyboardButton("🔙 Voltar ao Menu", callback_data="back_menu")]]
    await query.message.edit_caption(
        caption=text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_inventory(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user_id = str(update.effective_user.id)
    p = get_player_data(user_id)

    inventory = p.get("inventory", [])
    
    if not inventory:
        text = "🎒 <b>Seu Inventário</b>\n\nSua mochila está vazia no momento. Explore o mundo para encontrar itens!"
    else:
        items_str = "\n".join([f"🔹 {item['nome']} (<i>{item['efeito']}</i>)" for item in inventory])
        text = f"🎒 <b>Seu Inventário</b>\n\n{items_str}"
    
    keyboard = [[InlineKeyboardButton("🔙 Voltar ao Menu", callback_data="back_menu")]]
    await query.message.edit_caption(
        caption=text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML"
    )

async def show_admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if update.effective_user.username != ADMIN_USERNAME:
        await query.answer("🚫 Acesso Negado!", show_alert=True)
        return

    players = load_players()
    total_players = len(players)
    
    text = (
        "🛡️ <b>PAINEL DO ADMINISTRADOR</b>\n\n"
        f"👥 <b>Jogadores Registrados:</b> {total_players}\n"
        "🛠️ <i>Status do Sistema:</i> Operacional\n\n"
        "O que deseja gerenciar?"
    )
    
    keyboard = [[InlineKeyboardButton("🔙 Voltar ao Menu", callback_data="back_menu")]]
    await query.message.edit_caption(caption=text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    response = get_game_response("/help", "")
    await update.message.reply_html(response)

async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    response = get_game_response("/ping", "")
    await update.message.reply_text(response)

# --- Configuração do Bot e Servidor Web ---
token = os.getenv("TELEGRAM_TOKEN")
if not token:
    logger.error("TELEGRAM_TOKEN não configurado!")
    token = "dummy_token" # Evita quebrar o build do FastAPI antes de configurar o ENV

application = Application.builder().token(token).build()

# Registra os handlers de comando no Telegram
application.add_handler(CommandHandler("start", start))
application.add_handler(CommandHandler("help", help_command))
application.add_handler(CommandHandler("ping", ping))
application.add_handler(CallbackQueryHandler(class_button))
application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

@asynccontextmanager
async def lifespan(app: FastAPI):
    if token != "dummy_token":
        await application.initialize()
        await application.start()
        if application.updater:
            await application.updater.start_polling()
        logger.info("Bot Telegram iniciado.")
    else:
        logger.warning("Bot não iniciado: Token ausente.")
        
    yield
    
    if token != "dummy_token":
        if application.updater:
            await application.updater.stop()
        await application.stop()
        await application.shutdown()
        logger.info("Bot Telegram desligado.")

web_app = FastAPI(lifespan=lifespan)

# Rota principal para carregar a interface HTML
@web_app.get("/", response_class=HTMLResponse)
async def get_index():
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return "<h1>Arquivo index.html não encontrado!</h1>"

if __name__ == "__main__":
    # O Render define automaticamente a porta através da variável de ambiente PORT
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(web_app, host="0.0.0.0", port=port)