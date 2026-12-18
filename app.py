import streamlit as st
import streamlit.components.v1 as components
import random
import time
import csv
import os
import re
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials

# --- PAGE CONFIGURATION ---
st.set_page_config(page_title="UI Alert Fatigue & Reaction Study", page_icon="🧠", layout="centered")

CSV_FILE = "experiment_data.csv"
TARGET_PER_CONDITION = 5
CONDITIONS = [
    "Clean UI (Baseline)",
    "Visual Clutter (Distractions)",
    "Cognitive Load (Remembering an OTP)"
]

# Pool of realistic distracting notifications for Visual Clutter
CLUTTER_PINGS = [
    ("WhatsApp • Rahul", "bro are you free rn? call me fast!!", "just now", "#25D366"),
    ("Gmail • Urgent", "Internship Shortlist Update - Action Required", "now", "#ef4444"),
    ("System • Battery Low", "Battery Low (14%) — Turn on Power Saver", "now", "#f59e0b"),
    ("Swiggy • Live Order", "Your order is arriving in 3 mins! Rider is nearby", "now", "#f97316"),
    ("Calendar • Reminder", "Team Sync starts in 5 minutes — Join Meet", "1m ago", "#3b82f6"),
    ("Instagram • Direct", "4 new unread messages in your group chat", "now", "#ec4899"),
]

# Randomized screen positions (attacks foveal, parafoveal & peripheral fields)
PING_POSITIONS = [
    "top: 72px; left: 50%; transform: translateX(-50%);",       # Top-center (right above stimulus)
    "top: 38%; left: 50%; transform: translate(-50%, -50%);",   # Near dead-center (foveal ambush)
    "top: 80px; left: 24px;",                                   # Top-left
    "top: 80px; right: 24px;",                                  # Top-right
    "bottom: 36px; left: 24px;",                                # Bottom-left
    "bottom: 36px; right: 24px;",                               # Bottom-right
]


@st.cache_resource
def get_gsheet():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"],
        scopes=scopes
    )
    client = gspread.authorize(creds)
    return client.open_by_url(st.secrets["sheet_url"]).sheet1


def get_counterbalanced_order(pid):
    digits = re.findall(r"\d+", pid)
    idx = (int(digits[0]) - 1) % 3 if digits else sum(ord(c) for c in pid) % 3
    return CONDITIONS[idx:] + CONDITIONS[:idx]


def play_ping_sound():
    components.html("""
    <script>
    try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const playTone = (freq, start, dur) => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(freq, ctx.currentTime + start);
            gain.gain.setValueAtTime(0.18, ctx.currentTime + start);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + start + dur);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start(ctx.currentTime + start);
            osc.stop(ctx.currentTime + start + dur);
        };
        playTone(880, 0, 0.12);
        playTone(1174, 0.09, 0.18);
    } catch (e) {}
    </script>
    """, height=0, width=0)


def render_ping_html(title, body, timestamp, accent="#25D366", pos_css=None):
    pos = pos_css or random.choice(PING_POSITIONS)
    floating_style = (
        f"position: fixed; {pos} width: 340px; z-index: 99999; "
        "box-shadow: 0 14px 36px rgba(0,0,0,0.75); border: 1px solid rgba(255,255,255,0.18);"
    )
    return (
        f'<div class="os-notif" style="border-left: 5px solid {accent}; {floating_style}">'
        f'<div><div class="os-notif-title">{title}</div>'
        f'<div class="os-notif-body">{body}</div></div>'
        f'<div class="os-notif-time">{timestamp}</div>'
        f'</div>'
    )


# --- CUSTOM CSS FOR REALISTIC PINGS & SMS BANNERS ---
st.markdown("""
<style>
@keyframes pingDrop {
    0% { transform: scale(0.92); opacity: 0; }
    60% { transform: scale(1.02); opacity: 1; }
    100% { transform: scale(1); opacity: 1; }
}
.os-notif {
    background: linear-gradient(135deg, #1e2430 0%, #262d3d 100%);
    border-radius: 10px;
    padding: 12px 16px;
    animation: pingDrop 0.3s ease-out;
    display: flex;
    justify-content: space-between;
    align-items: center;
}
.os-notif-title {
    font-weight: 700;
    font-size: 14px;
    color: #f8fafc;
}
.os-notif-body {
    font-size: 13px;
    color: #cbd5e1;
    margin-top: 2px;
}
.os-notif-time {
    font-size: 11px;
    color: #94a3b8;
    white-space: nowrap;
    margin-left: 12px;
}
.sms-otp-box {
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    border: 2px solid #38bdf8;
    border-radius: 14px;
    padding: 22px;
    text-align: center;
    box-shadow: 0 0 24px rgba(56, 189, 248, 0.25);
    animation: pingDrop 0.3s ease-out;
    margin: 10px 0;
}
.sms-otp-code {
    font-family: monospace;
    font-size: 36px;
    font-weight: 800;
    letter-spacing: 10px;
    color: #38bdf8;
    margin-top: 6px;
}
</style>
""", unsafe_allow_html=True)

# --- INITIALIZE SESSION STATE ---
if "stage" not in st.session_state:
    st.session_state.stage = "instructions"
if "practice_step" not in st.session_state:
    st.session_state.practice_step = 0
if "practice_active" not in st.session_state:
    st.session_state.practice_active = False
if "practice_preparing" not in st.session_state:
    st.session_state.practice_preparing = False
if "practice_feedback" not in st.session_state:
    st.session_state.practice_feedback = ""

if "auto_pid" not in st.session_state:
    st.session_state.auto_pid = f"P-{random.randint(1000, 9999)}"
if "trials" not in st.session_state:
    st.session_state.trials = []
if "trial_active" not in st.session_state:
    st.session_state.trial_active = False
if "is_preparing" not in st.session_state:
    st.session_state.is_preparing = False
if "start_time" not in st.session_state:
    st.session_state.start_time = None
if "stimulus_type" not in st.session_state:
    st.session_state.stimulus_type = None
if "trial_count" not in st.session_state:
    st.session_state.trial_count = 0
if "current_otp" not in st.session_state:
    st.session_state.current_otp = ""
if "awaiting_otp" not in st.session_state:
    st.session_state.awaiting_otp = False
if "otp_feedback" not in st.session_state:
    st.session_state.otp_feedback = ""
if "active_ping" not in st.session_state:
    st.session_state.active_ping = None

# ==============================================================================
# STAGE 1: WELCOME & INSTRUCTIONS
# ==============================================================================
if st.session_state.stage == "instructions":
    st.title("UI Alert Fatigue & Reaction Time Study")
    st.markdown(
        "Welcome! This short study (~5 minutes) measures how **interface distractions and memory load** "
        "affect human decision speed and accuracy."
    )
    st.divider()

    st.subheader("Before You Begin - Instructions")
    st.markdown(
        "Kindly **use a laptop** to complete the study.\n\n"
        "You will complete **3 blocks** of 5 drops each (**15 real drops total**): "
        "*Clean UI*, *Visual Clutter*, and *Cognitive Load (2FA OTP)*.\n\n"
        "After clicking **Start new drop**, wait for the signal:\n"
        "- 🟢 **GREEN BAR (GO):** Click **Catch now!** as fast as you can.\n"
        "- 🔴 **RED BAR (NO-GO):** Do **NOT** catch it — click **Hold back** as fast as you can.\n\n"
        " **Please turn your device volume up slightly** so you can hear notification chimes during the study."
    )

    st.info(
        "First, you'll do a **2-drop warm-up practice run** (not recorded) so you can get used to the buttons and timing."
    )

    if st.button("Start Practice Run (2 Warm-up Drops)", type="primary", use_container_width=True):
        st.session_state.stage = "practice"
        st.session_state.practice_step = 0
        st.session_state.practice_active = False
        st.session_state.practice_preparing = False
        st.session_state.practice_feedback = ""
        st.rerun()

# ==============================================================================
# STAGE 2: UNLOGGED PRACTICE / WARM-UP (1 GO + 1 NOGO)
# ==============================================================================
elif st.session_state.stage == "practice":
    st.title("Practice Run (Not Recorded)")
    st.caption(f"Warm-up drop {min(st.session_state.practice_step + 1, 2)} of 2 — Get a feel for the Green & Red bars before the real study.")
    st.divider()

    if st.session_state.practice_feedback:
        st.info(st.session_state.practice_feedback)

    if st.session_state.practice_step >= 2:
        st.success("**Warm-up complete!** You're ready for the real 15-drop study (data logging starts now).")
        if st.button("Begin Real Study", type="primary", use_container_width=True):
            st.session_state.stage = "experiment"
            st.session_state.practice_feedback = ""
            st.rerun()

    elif not st.session_state.practice_active:
        if st.button(
            f"Start Practice Drop {st.session_state.practice_step + 1}",
            type="primary",
            use_container_width=True,
            disabled=st.session_state.practice_preparing
        ):
            st.session_state.practice_preparing = True
            st.rerun()

        if st.session_state.practice_preparing:
            st.session_state.practice_feedback = ""
            with st.spinner("Watch closely... preparing practice drop..."):
                time.sleep(random.uniform(1.2, 2.2))
            st.session_state.stimulus_type = "GO" if st.session_state.practice_step == 0 else "NOGO"
            st.session_state.practice_active = True
            st.session_state.practice_preparing = False
            st.rerun()

    else:
        if st.session_state.stimulus_type == "GO":
            st.markdown(
                "<div style='background-color:#2ecc71; padding:40px; border-radius:12px; text-align:center; color:white; font-size:28px; font-weight:bold;'>"
                "DROP! CATCH IT NOW!"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<div style='background-color:#e74c3c; padding:40px; border-radius:12px; text-align:center; color:white; font-size:28px; font-weight:bold;'>"
                "FALSE ALARM!"
                "</div>",
                unsafe_allow_html=True,
            )

        st.write("")
        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            if st.button("Catch now!", use_container_width=True):
                if st.session_state.stimulus_type == "GO":
                    st.session_state.practice_feedback = "Nice catch! That was a Green (GO) bar."
                else:
                    st.session_state.practice_feedback = "Oops! On a Red (NO-GO) bar, click **Hold back** instead."
                st.session_state.practice_step += 1
                st.session_state.practice_active = False
                st.rerun()
        with btn_col2:
            if st.button("Hold back", use_container_width=True):
                if st.session_state.stimulus_type == "NOGO":
                    st.session_state.practice_feedback = "Great control! You held back on the Red (NO-GO) bar."
                else:
                    st.session_state.practice_feedback = "On a Green (GO) bar, click **Catch now!** as fast as possible."
                st.session_state.practice_step += 1
                st.session_state.practice_active = False
                st.rerun()

# ==============================================================================
# STAGE 3: MAIN EXPERIMENT (15 RECORDED TRIALS — 2AFC DECISION PARADIGM)
# ==============================================================================
else:
    st.title("UI Alert Fatigue & Reaction Time Study")
    st.markdown(
        "Measures how **interface clutter and cognitive load** affect decision speed and accuracy (2AFC Choice Reaction Time paradigm)."
    )

    col1, col2 = st.columns(2)
    with col1:
        participant_id = st.text_input(
            "Anonymous Participant ID (auto-assigned)",
            value=st.session_state.auto_pid,
            disabled=True
        )

    pid_clean = participant_id.strip()
    ordered_conditions = get_counterbalanced_order(pid_clean)
    user_trials = [t for t in st.session_state.trials if t["participant_id"] == pid_clean]
    condition = next(
        (c for c in ordered_conditions if sum(1 for t in user_trials if t["condition"] == c) < TARGET_PER_CONDITION),
        ordered_conditions[-1]
    )
    block_num = min(len(user_trials) // TARGET_PER_CONDITION + 1, 3)

    with col2:
        st.text_input(f"Assigned UI Condition (Block {block_num} of 3)", value=condition, disabled=True)

    st.divider()

    if condition == "Cognitive Load (Remembering an OTP)":
        st.info("🔐 **2FA Authorization:** Before each drop, you'll get a heads-up alert followed by a 6-digit SMS code. Memorize it, react to the drop, then enter it.")

    # --- SAVE TO LOCAL CSV + GOOGLE SHEETS ---
    def save_to_csv(record):
        file_exists = os.path.exists(CSV_FILE)
        with open(CSV_FILE, mode="a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=record.keys())
            if not file_exists:
                writer.writeheader()
            writer.writerow(record)

        try:
            if "gcp_service_account" in st.secrets and "sheet_url" in st.secrets:
                sheet = get_gsheet()
                row = [
                    record["timestamp"],
                    record["participant_id"],
                    record["condition"],
                    record["block_order"],
                    record["trial_number"],
                    record["stimulus"],
                    record["outcome"],
                    record["reaction_time_ms"],
                    record["otp_correct"],
                ]
                sheet.append_row(row, value_input_option="USER_ENTERED")
        except Exception:
            # Running locally without secrets.toml, or temporary Sheets error — local CSV already saved
            pass

    def log_trial(outcome, rt_ms):
        st.session_state.trial_count += 1
        record = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "participant_id": pid_clean,
            "condition": condition,
            "block_order": block_num,
            "trial_number": st.session_state.trial_count,
            "stimulus": st.session_state.stimulus_type,
            "outcome": outcome,
            "reaction_time_ms": round(rt_ms, 2) if rt_ms is not None else "",
            "otp_correct": ""
        }
        st.session_state.trials.append(record)

        st.session_state.trial_active = False
        st.session_state.active_ping = None
        if condition == "Cognitive Load (Remembering an OTP)":
            st.session_state.awaiting_otp = True
        else:
            save_to_csv(record)

    all_completed = len(user_trials) >= TARGET_PER_CONDITION * len(CONDITIONS)

    if not st.session_state.trial_active:
        if st.session_state.awaiting_otp:
            st.markdown("""
            <style>
            div[data-testid="stForm"] input {
                letter-spacing: 16px;
                font-size: 26px;
                font-weight: bold;
                text-align: center;
                font-family: monospace;
            }
            div[data-testid="stNumberInput"] button {
                display: none;
            }
            </style>
            """, unsafe_allow_html=True)

            with st.form("otp_form", clear_on_submit=False):
                otp_val = st.number_input(
                    "Enter the 6-digit OTP you just memorized (then press Enter):",
                    min_value=0,
                    max_value=999999,
                    value=None,
                    step=1,
                    format="%d",
                    placeholder="______",
                    key=f"otp_input_{st.session_state.trial_count}"
                )
                submitted = st.form_submit_button("Submit OTP", type="primary", use_container_width=True)

                if submitted:
                    if otp_val is None or len(str(int(otp_val))) != 6:
                        st.error("Please enter all 6 digits (100000–999999).")
                    else:
                        is_correct = str(int(otp_val)) == str(st.session_state.current_otp)
                        st.session_state.otp_feedback = "OTP recorded."

                        if st.session_state.trials:
                            st.session_state.trials[-1]["otp_correct"] = is_correct
                            save_to_csv(st.session_state.trials[-1])

                        st.session_state.awaiting_otp = False
                        st.rerun()

        elif not all_completed:
            if st.session_state.otp_feedback:
                st.info(st.session_state.otp_feedback)

            if st.button(
                "Start new drop",
                type="primary",
                use_container_width=True,
                disabled=st.session_state.is_preparing
            ):
                st.session_state.is_preparing = True
                st.rerun()

            if st.session_state.is_preparing:
                st.session_state.otp_feedback = ""
                st.session_state.current_otp = str(random.randint(100000, 999999))

                if condition == "Cognitive Load (Remembering an OTP)":
                    otp_slot = st.empty()
                    otp_slot.warning("**Incoming 2FA SMS... Get ready to memorize your code!**")
                    time.sleep(1.3)

                    otp_slot.markdown(
                        f'<div class="sms-otp-box">'
                        f'<div style="font-size:13px; color:#94a3b8; font-weight:600;">📩 MESSAGES • BANK-2FA (Just now)</div>'
                        f'<div class="sms-otp-code">{st.session_state.current_otp}</div>'
                        f'<div style="font-size:12px; color:#cbd5e1; margin-top:6px;">Memorize this 6-digit code — disappearing shortly...</div>'
                        f'</div>',
                        unsafe_allow_html=True
                    )
                    time.sleep(2.5)
                    otp_slot.empty()

                ping_slot = st.empty()
                wait_time = random.uniform(1.5, 3.5)

                if condition == "Visual Clutter (Distractions)":
                    p1 = random.choice(CLUTTER_PINGS)
                    pos1 = random.choice(PING_POSITIONS)
                    ping_slot.markdown(render_ping_html(*p1, pos_css=pos1), unsafe_allow_html=True)
                    play_ping_sound()
                    time.sleep(wait_time / 2)

                    p2 = random.choice([p for p in CLUTTER_PINGS if p != p1])
                    pos2 = random.choice([pos for pos in PING_POSITIONS if pos != pos1])
                    ping_slot.markdown(render_ping_html(*p2, pos_css=pos2), unsafe_allow_html=True)
                    play_ping_sound()
                    time.sleep(wait_time / 2)
                    st.session_state.active_ping = (p2, pos2)
                else:
                    with st.spinner("Watch closely... preparing drop..."):
                        time.sleep(wait_time)

                st.session_state.stimulus_type = random.choices(["GO", "NOGO"], weights=[0.60, 0.40])[0]
                st.session_state.start_time = time.time()
                st.session_state.trial_active = True
                st.session_state.is_preparing = False
                st.rerun()

    else:
        if condition == "Visual Clutter (Distractions)" and st.session_state.active_ping:
            p_data, p_pos = st.session_state.active_ping
            st.markdown(render_ping_html(*p_data, pos_css=p_pos), unsafe_allow_html=True)

        if st.session_state.stimulus_type == "GO":
            st.markdown(
                "<div style='background-color:#2ecc71; padding:40px; border-radius:12px; text-align:center; color:white; font-size:28px; font-weight:bold;'>"
                "DROP! CATCH IT NOW!"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<div style='background-color:#e74c3c; padding:40px; border-radius:12px; text-align:center; color:white; font-size:28px; font-weight:bold;'>"
                "FALSE ALARM!"
                "</div>",
                unsafe_allow_html=True,
            )

        st.write("")
        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            if st.button("Catch now!", use_container_width=True):
                rt = (time.time() - st.session_state.start_time) * 1000
                if st.session_state.stimulus_type == "GO":
                    log_trial("Hit (Correct)", rt)
                else:
                    log_trial("False Alarm (Error)", rt)
                st.rerun()
        with btn_col2:
            if st.button("Hold back", use_container_width=True):
                rt = (time.time() - st.session_state.start_time) * 1000
                if st.session_state.stimulus_type == "NOGO":
                    log_trial("Correct Inhibition", rt)
                else:
                    log_trial("Miss (Omission)", rt)
                st.rerun()

    # --- PARTICIPANT PROGRESS TRACKER (15 TOTAL: 5 PER CATEGORY) ---
    st.divider()
    st.subheader(f"Your Progress ({min(len(user_trials), 15)} / 15 Total Attempts)")

    p_cols = st.columns(3)
    short_names = ["Clean UI", "Visual Clutter", "Cognitive Load"]
    all_done = True

    for idx, cond in enumerate(CONDITIONS):
        done = sum(1 for t in user_trials if t["condition"] == cond)
        remaining = max(0, TARGET_PER_CONDITION - done)
        if remaining > 0:
            all_done = False

        with p_cols[idx]:
            status_text = "Done!" if remaining == 0 else f"{remaining} left"
            st.metric(
                label=short_names[idx],
                value=f"{min(done, TARGET_PER_CONDITION)} / {TARGET_PER_CONDITION}",
                delta=status_text,
                delta_color="normal" if remaining == 0 else "off"
            )

    if all_done:
        st.success("🎉 You have completed all 15 attempts (5 per category)! Thank you for participating.")
