def show_colors():
    text = ">>> Color Test <<<"
    colors = {
        # Reds / Oranges
        "Red (31)": "\033[31m",
        "Bright Red (91)": "\033[91m",
        "Orange (208)": "\033[38;5;208m", #

        # Yellows
        "Yellow (33)": "\033[33m",
        "Bright Yellow (93)": "\033[93m",

        # Greens
        "Green (32)": "\033[32m",
        "Bright Green (92)": "\033[92m",
        "Dark Green (22)": "\033[38;5;22m",
        "Forest Green (28)": "\033[38;5;28m",
        "Lime Green (46)": "\033[38;5;46m",
        "Spring Green (48)": "\033[38;5;48m",
        "Sea Green (85)": "\033[38;5;85m",
        "Mint Green (121)": "\033[38;5;121m",
        "Pale Green (120)": "\033[38;5;120m",

        # Blues / Cyans
        "Blue (34)": "\033[34m",
        "Bright Blue (94)": "\033[94m",
        "Cyan (36)": "\033[36m",
        "Bright Cyan (96)": "\033[96m",
        "Aqua (51)": "\033[38;5;51m",

        # Purples / Magentas
        "Magenta (35)": "\033[35m",
        "Bright Magenta (95)": "\033[95m",
        "Medium Purple (141)": "\033[38;5;141m",
        "Bright Lilac (177)": "\033[38;5;177m",
        "Deep Purple (55)": "\033[38;5;55m",
        "Pink (213)": "\033[38;5;213m",

        # new
        "Turquoise (45)": "\033[38;5;45m",
        "Teal (30)": "\033[38;5;30m",
        "Coral (209)": "\033[38;5;209m",
        "Gold (220)": "\033[38;5;220m",
        "Olive (100)": "\033[38;5;100m",
        "Lavender (183)": "\033[38;5;183m",
        "Hot Pink (205)": "\033[38;5;205m",
        "Sky Blue (117)": "\033[38;5;117m",
        "Indigo (54)": "\033[38;5;54m",
        "Beige (223)": "\033[38;5;223m",
    }
    reset = "\033[0m"

    for name, code in colors.items():
        logger.log(f"{code}{name}: {text}{reset}")

if __name__ == "__main__":
    show_colors()
