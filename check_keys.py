"""Show exactly which keys Python can see. Run:  python check_keys.py

Press the key you want to use for push-to-talk (try F8, Fn+F8, F9, right Ctrl...).
Each press/release is printed. If nothing prints for a key, the keyboard or
another program is swallowing it and Trillion can't use that key either.
Press Esc (or wait 40 seconds) to finish.
Privacy: it only prints to this window and saves nothing. Don't type passwords
while it runs.
"""
import threading

from pynput import keyboard

done = threading.Event()
seen: list[str] = []


def label(key) -> str:
    if isinstance(key, keyboard.Key):
        return str(key)  # e.g. Key.f8, Key.ctrl_r, Key.media_volume_mute
    char = getattr(key, "char", None)
    return f"character {char!r}" if char else f"key code vk={getattr(key, 'vk', '?')}"


def on_press(key):
    name = label(key)
    print(f"  pressed : {name}")
    if name not in seen:
        seen.append(name)
    if key == keyboard.Key.esc:
        done.set()
        return False


def on_release(key):
    print(f"  released: {label(key)}")


print("Listening. Press the push-to-talk key a few times. Esc to finish.\n")
with keyboard.Listener(on_press=on_press, on_release=on_release):
    done.wait(40)

print("\nKeys seen:", ", ".join(seen) if seen else "none")
if any("media" in s for s in seen):
    print("A 'media' key name means that key is in media mode (mute/volume), so it never")
    print("arrives as F8. Use Fn+F8, switch Fn Lock, or pick a different key.")
if not seen or seen == ["Key.esc"]:
    print("Nothing besides Esc registered: the keyboard hook may be blocked (try running the")
    print("terminal normally, not as admin, and pause antivirus/keyboard utilities).")
