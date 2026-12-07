"""Big start-up banner for the terminal (shown by run_windows.bat / python backend/app.py)."""
import os
import sys

ART = r"""
 █████╗  ██████╗ ██████╗ ██╗    ███████╗██╗  ██╗ ██████╗ ██████╗
██╔══██╗██╔════╝ ██╔══██╗██║    ██╔════╝██║  ██║██╔═══██╗██╔══██╗
███████║██║  ███╗██████╔╝██║    ███████╗███████║██║   ██║██████╔╝
██╔══██║██║   ██║██╔══██╗██║    ╚════██║██╔══██║██║   ██║██╔═══╝
██║  ██║╚██████╔╝██║  ██║██║    ███████║██║  ██║╚██████╔╝██║
╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝╚═╝    ╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═╝
""".strip("\n")

# deep green -> leaf green -> harvest gold, one colour per row
ROWS = [(22, 163, 74), (34, 197, 94), (74, 222, 128), (163, 230, 53), (250, 204, 21), (245, 158, 11)]


def _color_ok():
    if os.getenv("NO_COLOR") or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")  # turns on colour codes in the Windows console
    return True


def show(port):
    color = _color_ok()
    c = (lambda rgb, s: f"\033[1;38;2;{rgb[0]};{rgb[1]};{rgb[2]}m{s}\033[0m") if color else (lambda rgb, s: s)
    dim = (lambda s: f"\033[2m{s}\033[0m") if color else (lambda s: s)
    lines = [""] + [c(ROWS[i], "  " + row) for i, row in enumerate(ART.splitlines())]
    lines += ["", "  " + c((134, 239, 172), "Fresh from the farm. Fair for the farmer."), "",
              "  " + dim("Marketplace  ·  Mandi prices  ·  Price forecasts  ·  Auctions  ·  Deliveries"), "",
              "  " + c((255, 255, 255), "Running at:  ") + c((74, 222, 128), f"http://localhost:{port}"),
              "  " + dim("Open that link in your browser.  Press CTRL + C to stop."), ""]
    text = "\n".join(lines)
    try:
        print(text, flush=True)
    except UnicodeEncodeError:  # console that cannot show the block letters
        print(f"\n  AGRI SHOP is running!  Open:  http://localhost:{port}\n  Press CTRL + C to stop.\n", flush=True)
