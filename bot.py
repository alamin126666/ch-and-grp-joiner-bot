import html
import json
import logging
import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
    UserNotParticipantError,
    UserPrivacyRestrictedError,
)
from telethon.tl.functions.channels import (
    GetParticipantRequest,
    InviteToChannelRequest,
)
from telethon.tl.functions.contacts import AddContactRequest
from telethon.tl.functions.messages import AddChatUserRequest
from telegram import (
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ChatMemberStatus, ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID_RAW = os.getenv("OWNER_ID", "").strip()
OWNER_ID = int(OWNER_ID_RAW) if OWNER_ID_RAW.isdigit() else 0

API_ID_RAW = os.getenv("API_ID", "").strip()
API_ID = int(API_ID_RAW) if API_ID_RAW.isdigit() else 0
API_HASH = os.getenv("API_HASH", "").strip()

DATA_FILE = Path(__file__).parent / "bot_data.json"
SESSION_FILE = str(Path(__file__).parent / "userbot")

BTN_JOIN_MEMBER = "JOIN MEMBER"
BTN_CH_GP_SET = "CH/GP SET"
BTN_ACCOUNT_LOGIN = "ACCOUNT LOGIN"

(
    WAITING_FOR_TARGET_CHAT,
    WAITING_FOR_USERNAME,
    WAITING_FOR_PHONE,
    WAITING_FOR_OTP,
    WAITING_FOR_2FA,
) = range(5)

user_client: Optional[TelegramClient] = None


class DirectAddBlocked(Exception):
    """Telegram invite accept kore nai (missing invitee / join hoy nai)."""


def load_data() -> dict:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"target_chat": None, "target_title": None}


def save_data(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_JOIN_MEMBER), KeyboardButton(BTN_CH_GP_SET)],
            [KeyboardButton(BTN_ACCOUNT_LOGIN)],
        ],
        resize_keyboard=True,
    )


def is_owner(update: Update) -> bool:
    user = update.effective_user
    return bool(user and OWNER_ID and user.id == OWNER_ID)


def parse_chat_identifier(text: str) -> Optional[str | int]:
    text = text.strip()
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    match = re.search(r"(?:https?://)?t\.me/([A-Za-z0-9_]{4,})", text)
    if match:
        username = match.group(1)
        if not username.startswith("+"):
            return f"@{username}"
    if re.fullmatch(r"@[A-Za-z0-9_]{4,}", text):
        return text
    return None


async def get_user_client() -> Optional[TelegramClient]:
    global user_client
    if not API_ID or not API_HASH:
        return None
    if user_client is None:
        user_client = TelegramClient(SESSION_FILE, API_ID, API_HASH)
    if not user_client.is_connected():
        await user_client.connect()
    return user_client


async def is_userbot_authorized() -> bool:
    client = await get_user_client()
    if not client:
        return False
    return await client.is_user_authorized()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        await update.message.reply_text(
            "<blockquote><b>⛔ Access Denied</b>\n"
            "This bot is private and restricted to the owner only.</blockquote>",
            parse_mode=ParseMode.HTML,
        )
        return ConversationHandler.END

    data = load_data()
    current_chat = data.get("target_title") or data.get("target_chat") or "Not Set"
    logged_in = await is_userbot_authorized()
    account_status = "Connected ✅" if logged_in else "Not Logged In ❌"

    welcome_text = (
        "<b>👋 Welcome, Owner!</b>\n\n"
        "<blockquote>"
        "<b>🤖 Channel &amp; Group Joiner Bot</b>\n"
        "Manage and directly add members to your configured Telegram channel or group."
        "</blockquote>\n\n"
        "<blockquote expandable>"
        "<b>📋 Bot Information &amp; Status</b>\n"
        f"• <b>Current Target:</b> <code>{current_chat}</code>\n"
        f"• <b>Adder Account:</b> {account_status}\n"
        "• <b>Access Mode:</b> Owner Only\n"
        "• <b>Controls:</b>\n"
        "  1. <b>[ CH/GP SET ]</b> — Set your target channel/group via link, @username, or ID.\n"
        "  2. <b>[ ACCOUNT LOGIN ]</b> — Log in a Telegram account to directly add members.\n"
        "  3. <b>[ JOIN MEMBER ]</b> — Enter a user's @username to add them to the target."
        "</blockquote>\n\n"
        "<i>Select an option from the keyboard below:</i>"
    )

    await update.message.reply_text(
        welcome_text,
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(),
    )
    return ConversationHandler.END


async def ch_gp_set_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    await update.message.reply_text(
        "<blockquote>"
        "<b>⚙️ Set Target Channel / Group</b>\n\n"
        "Please send the <b>Channel/Group Link</b> (e.g. <code>https://t.me/mychannel</code> or <code>@mychannel</code>) "
        "or the <b>Chat ID</b> (e.g. <code>-1001234567890</code>) if it is private.\n\n"
        "<i>Make sure both this bot and your adder account are Admins in that channel/group.</i>"
        "</blockquote>",
        parse_mode=ParseMode.HTML,
    )
    return WAITING_FOR_TARGET_CHAT


async def ch_gp_set_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    raw_input = update.message.text.strip()
    chat_id = parse_chat_identifier(raw_input)

    if chat_id is None:
        await update.message.reply_text(
            "<blockquote><b>❌ Invalid Format</b>\n"
            "Please send a valid public link (<code>https://t.me/name</code>), "
            "<code>@username</code>, or numeric Chat ID (<code>-100...</code>).\n"
            "<i>Private invite links (+...) cannot be resolved by ID; use the numeric Chat ID instead.</i></blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END

    try:
        chat = await context.bot.get_chat(chat_id)
    except TelegramError as e:
        await update.message.reply_text(
            f"<blockquote><b>❌ Failed to Verify Chat</b>\n"
            f"Error: <code>{html.escape(e.message)}</code>\n"
            "Make sure the bot is added to the channel/group and the link/ID is correct.</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END

    # Channel-e bot admin na hole / member list hidden thakle
    # get_chat_member "Member list is inaccessible" error dey.
    # Tokhon target save atke na rekhe administrators list diye
    # abar check kori; tao na hole warning diye save kore di —
    # direct add adder account diyei hoy, bot admin shudhu
    # one-time invite link fallback-er jonno lage.
    bot_is_admin = False
    try:
        bot_member = await context.bot.get_chat_member(chat.id, context.bot.id)
        bot_is_admin = bot_member.status in (
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        )
    except TelegramError:
        try:
            admins = await context.bot.get_chat_administrators(chat.id)
            bot_is_admin = any(
                admin.user.id == context.bot.id for admin in admins
            )
        except TelegramError:
            bot_is_admin = False

    save_data({"target_chat": chat.id, "target_title": chat.title})
    title = html.escape(chat.title or str(chat.id))
    if bot_is_admin:
        status_line = "• <b>Bot Status:</b> Admin Verified"
    else:
        status_line = (
            "• <b>Bot Status:</b> ⚠️ Admin verify kora jay nai\n"
            "<i>Bot-ke oi channel/group-e Administrator koro, nahole "
            "one-time invite link banano jabe na. Direct add adder "
            "account diye hobe, adder account-ke admin rakho.</i>"
        )
    await update.message.reply_text(
        f"<blockquote><b>✅ Target Saved Successfully!</b>\n"
        f"• <b>Title:</b> {title}\n"
        f"• <b>Chat ID:</b> <code>{chat.id}</code>\n"
        f"{status_line}</blockquote>",
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(),
    )

    return ConversationHandler.END


async def account_login_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    if not API_ID or not API_HASH:
        await update.message.reply_text(
            "<blockquote><b>⚠️ Missing API Credentials</b>\n"
            "Please set <code>API_ID</code> and <code>API_HASH</code> in your <code>.env</code> file "
            "(get them from <code>my.telegram.org</code>).</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END

    client = await get_user_client()
    if client and await client.is_user_authorized():
        me = await client.get_me()
        await update.message.reply_text(
            f"<blockquote><b>✅ Account Already Logged In</b>\n"
            f"• <b>Name:</b> {me.first_name}\n"
            f"• <b>Username:</b> @{me.username or 'N/A'}\n"
            f"• <b>Phone:</b> <code>+{me.phone}</code>\n\n"
            "Send a new phone number (with country code) to switch accounts, or /cancel to keep this one.</blockquote>",
            parse_mode=ParseMode.HTML,
        )
        return WAITING_FOR_PHONE

    await update.message.reply_text(
        "<blockquote><b>🔐 Telegram Account Login</b>\n\n"
        "Please send the <b>Phone Number</b> with country code "
        "(e.g. <code>+8801700000000</code>):</blockquote>",
        parse_mode=ParseMode.HTML,
    )
    return WAITING_FOR_PHONE


async def account_login_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    phone = update.message.text.strip().replace(" ", "")
    client = await get_user_client()
    if not client:
        return ConversationHandler.END

    try:
        sent = await client.send_code_request(phone)
        context.user_data["login_phone"] = phone
        context.user_data["phone_code_hash"] = sent.phone_code_hash
        await update.message.reply_text(
            "<blockquote><b>📩 OTP Code Sent</b>\n"
            "Please enter the verification code you received on Telegram.\n"
            "<i>Tip: You can separate digits with spaces (e.g. <code>1 2 3 4 5</code>) so Telegram doesn't expire it.</i></blockquote>",
            parse_mode=ParseMode.HTML,
        )
        return WAITING_FOR_OTP
    except Exception as e:
        await update.message.reply_text(
            f"<blockquote><b>❌ Failed to Send Code</b>\nError: <code>{e}</code></blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END


async def account_login_otp(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    code = update.message.text.strip().replace(" ", "")
    phone = context.user_data.get("login_phone")
    phone_code_hash = context.user_data.get("phone_code_hash")
    client = await get_user_client()

    try:
        await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
        me = await client.get_me()
        await update.message.reply_text(
            f"<blockquote><b>✅ Login Successful!</b>\n"
            f"• <b>Account:</b> {me.first_name} (@{me.username or 'N/A'})\n"
            "This account will now be used to directly add members.</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END
    except SessionPasswordNeededError:
        await update.message.reply_text(
            "<blockquote><b>🔑 2FA Password Required</b>\n"
            "Please enter your Telegram Two-Step Verification password:</blockquote>",
            parse_mode=ParseMode.HTML,
        )
        return WAITING_FOR_2FA
    except (PhoneCodeInvalidError, PhoneCodeExpiredError) as e:
        await update.message.reply_text(
            f"<blockquote><b>❌ Invalid or Expired Code</b>\nError: <code>{e}</code>\n"
            "Please click <b>[ ACCOUNT LOGIN ]</b> to try again.</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END
    except Exception as e:
        await update.message.reply_text(
            f"<blockquote><b>❌ Login Failed</b>\nError: <code>{e}</code></blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END


async def account_login_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    password = update.message.text.strip()
    client = await get_user_client()

    try:
        await client.sign_in(password=password)
        me = await client.get_me()
        await update.message.reply_text(
            f"<blockquote><b>✅ Login Successful!</b>\n"
            f"• <b>Account:</b> {me.first_name} (@{me.username or 'N/A'})\n"
            "This account will now be used to directly add members.</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
    except Exception as e:
        await update.message.reply_text(
            f"<blockquote><b>❌ 2FA Login Failed</b>\nError: <code>{e}</code></blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )

    return ConversationHandler.END


async def join_member_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    data = load_data()
    if not data.get("target_chat"):
        await update.message.reply_text(
            "<blockquote><b>⚠️ No Channel/Group Set</b>\n"
            "Please use <b>[ CH/GP SET ]</b> first to configure your target channel or group.</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END

    await update.message.reply_text(
        f"<blockquote>"
        f"<b>👤 Add Member</b>\n"
        f"Target: <b>{data.get('target_title')}</b>\n\n"
        f"Please send the member's Telegram <b>@username</b>:"
        f"</blockquote>",
        parse_mode=ParseMode.HTML,
    )
    return WAITING_FOR_USERNAME


async def join_member_receive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_owner(update):
        return ConversationHandler.END

    username = update.message.text.strip()
    if not username.startswith("@"):
        username = f"@{username}"

    data = load_data()
    target_chat = data.get("target_chat")
    target_title = data.get("target_title")

    # Try direct add via Telethon userbot if logged in
    if await is_userbot_authorized():
        client = await get_user_client()
        try:
            user_entity = await client.get_input_entity(username)
            chat_entity = await client.get_entity(target_chat)

            # Adder account-er "Add subscribers" permission ache kina
            # agei check kori — permission off thakle invite kaj
            # korbe na, ar karon-ta clear kore bolte parbo.
            if hasattr(chat_entity, "megagroup") or hasattr(chat_entity, "broadcast"):
                try:
                    me = await client.get_me()
                    my_participant = await client(
                        GetParticipantRequest(
                            channel=chat_entity, participant=me
                        )
                    )
                    participant = getattr(my_participant, "participant", None)
                    admin_rights = getattr(participant, "admin_rights", None)
                    is_creator = type(participant).__name__ == (
                        "ChannelParticipantCreator"
                    )
                    logger.info(
                        "Adder account id=%s username=%s participant=%s admin_rights=%s",
                        me.id,
                        getattr(me, "username", None),
                        type(participant).__name__,
                        admin_rights,
                    )
                    if not is_creator and (
                        admin_rights is None
                        or not getattr(admin_rights, "invite_users", False)
                    ):
                        raise DirectAddBlocked(
                            "Adder account-er 'Add subscribers' permission "
                            "OFF ache. Channel owner account theke adder "
                            "account-er admin permission-e giye 'Add "
                            "subscribers' ON kore dao."
                        )
                except DirectAddBlocked:
                    raise
                except Exception as e:
                    logger.warning("Adder permission check fail: %s", e)

            # Telegram shudhu adder account-er contact list-e thaka
            # user-kei channel/group-e invite korte dey. Contact-e
            # na thakle invite chupchap fail hoy (join hoy na, kintu
            # error-o ashe na). Tai age contact-e add kore verify kori
            # contact sotti add hoyeche kina.
            full_user = None
            try:
                full_user = await client.get_entity(username)
            except Exception as e:
                logger.warning("get_entity(%s) fail: %s", username, e)
            contact_target = full_user or user_entity
            first_name = (
                getattr(full_user, "first_name", None)
                or username.lstrip("@")[:64]
                or "Member"
            )
            for privacy_exception in (False, True):
                try:
                    contact_result = await client(
                        AddContactRequest(
                            id=contact_target,
                            first_name=first_name,
                            last_name=getattr(full_user, "last_name", "") or "",
                            phone=getattr(full_user, "phone", "") or "",
                            add_phone_privacy_exception=privacy_exception,
                        )
                    )
                    users = getattr(contact_result, "users", []) or []
                    is_contact = any(
                        getattr(u, "contact", False) for u in users
                    )
                    logger.info(
                        "AddContact(%s, privacy_exception=%s) contact=%s users=%s",
                        username,
                        privacy_exception,
                        is_contact,
                        [(u.id, getattr(u, "contact", None)) for u in users],
                    )
                    if is_contact:
                        break
                except Exception as e:
                    logger.warning(
                        "AddContact(%s) fail: %s", username, e
                    )

            if hasattr(chat_entity, "megagroup") or hasattr(chat_entity, "broadcast"):
                result = await client(
                    InviteToChannelRequest(channel=chat_entity, users=[user_entity])
                )
                # Invite fail hole Telegram error dey na, result-e
                # missing_invitees diye janay. Oita check na korle
                # join na hoyeo "Added" message chole jay.
                missing = getattr(result, "missing_invitees", None) or []
                logger.info(
                    "Invite result missing_invitees=%s", missing
                )
                if missing:
                    invitee = missing[0]
                    premium_required = getattr(
                        invitee, "premium_required", False
                    )
                    premium_would_allow = getattr(
                        invitee, "premium_would_allow_invite", False
                    )
                    if premium_required or premium_would_allow:
                        reason = (
                            "Telegram bolche ei user-ke add korte adder "
                            "account-e Premium lagbe (user-er privacy "
                            "setting: shudhu Premium user add korte parbe)."
                        )
                    else:
                        reason = (
                            "Telegram invite accept kore nai. Privacy "
                            "off thakleo adder account restricted/spam-"
                            "limited hole, ba user adder-er contact-e "
                            "na thakle emon hoy. Adder account theke "
                            "manually channel-e add kore dekho hoy kina."
                        )
                    raise DirectAddBlocked(reason)

                # Sotti join hoyeche kina verify kori
                try:
                    await client(
                        GetParticipantRequest(
                            channel=chat_entity, participant=user_entity
                        )
                    )
                except UserNotParticipantError:
                    raise DirectAddBlocked(
                        "Invite pathano hoyeche kintu member join hoy nai "
                        "(privacy restriction hote pare)."
                    )
            else:
                await client(AddChatUserRequest(chat_id=chat_entity.id, user_id=user_entity, fwd_limit=10))

            await update.message.reply_text(
                f"<blockquote><b>✅ Member Added Directly!</b>\n"
                f"• <b>Member:</b> <code>{html.escape(username)}</code>\n"
                f"• <b>Target:</b> {html.escape(str(target_title))}</blockquote>",
                parse_mode=ParseMode.HTML,
                reply_markup=main_keyboard(),
            )
            return ConversationHandler.END
        except DirectAddBlocked as e:
            await update.message.reply_text(
                f"<blockquote><b>⚠️ Direct Add Hoy Nai</b>\n"
                f"<code>{html.escape(username)}</code> join kore nai.\n"
                f"Reason: {html.escape(str(e))}\n"
                "Generating a 1-use invite link instead...</blockquote>",
                parse_mode=ParseMode.HTML,
            )
        except UserPrivacyRestrictedError:
            await update.message.reply_text(
                f"<blockquote><b>⚠️ Privacy Restricted</b>\n"
                f"<code>{username}</code> has privacy settings that block direct adding. "
                "Generating a 1-use invite link instead...</blockquote>",
                parse_mode=ParseMode.HTML,
            )
        except FloodWaitError as e:
            await update.message.reply_text(
                f"<blockquote><b>⏳ FloodWait</b>\n"
                f"Telegram rate-limited the account for <code>{e.seconds}s</code>. "
                "Generating a 1-use invite link instead...</blockquote>",
                parse_mode=ParseMode.HTML,
            )
        except Exception as e:
            await update.message.reply_text(
                f"<blockquote><b>⚠️ Direct Add Failed</b>\n"
                f"Reason: <code>{e}</code>\n"
                "Generating a 1-use invite link instead...</blockquote>",
                parse_mode=ParseMode.HTML,
            )

    # Fallback: 1-use invite link via Bot API
    try:
        invite = await context.bot.create_chat_invite_link(
            chat_id=target_chat,
            name=f"Invite for {username}",
            member_limit=1,
        )
        await update.message.reply_text(
            f"<blockquote>"
            f"<b>🔗 Single-Use Invite Link Created</b>\n"
            f"• <b>Member:</b> <code>{username}</code>\n"
            f"• <b>Target:</b> {target_title}\n"
            f"• <b>Invite Link:</b> {invite.invite_link}"
            f"</blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
    except TelegramError as e:
        await update.message.reply_text(
            f"<blockquote><b>❌ Action Failed</b>\n"
            f"Error: <code>{e.message}</code></blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )

    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if is_owner(update):
        await update.message.reply_text(
            "<blockquote><b>🚫 Action Cancelled</b></blockquote>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
    return ConversationHandler.END


def main() -> None:
    if not BOT_TOKEN or not OWNER_ID:
        raise RuntimeError("Please set BOT_TOKEN and OWNER_ID in your .env file.")

    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(f"^{re.escape(BTN_CH_GP_SET)}$"), ch_gp_set_prompt),
            MessageHandler(filters.Regex(f"^{re.escape(BTN_JOIN_MEMBER)}$"), join_member_prompt),
            MessageHandler(filters.Regex(f"^{re.escape(BTN_ACCOUNT_LOGIN)}$"), account_login_prompt),
        ],
        states={
            WAITING_FOR_TARGET_CHAT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ch_gp_set_receive)
            ],
            WAITING_FOR_USERNAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, join_member_receive)
            ],
            WAITING_FOR_PHONE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, account_login_phone)
            ],
            WAITING_FOR_OTP: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, account_login_otp)
            ],
            WAITING_FOR_2FA: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, account_login_2fa)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)

    logger.info("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
