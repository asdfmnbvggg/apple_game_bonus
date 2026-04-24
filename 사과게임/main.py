import math
import random
import time
from pathlib import Path
import tkinter as tk


ROWS = 10
COLS = 17
TARGET_SUM = 10
CELL_GAP = 8
TIME_LIMIT = 90
BONUS_TRIGGER_COUNT = 3
BONUS_TRIGGER_WINDOW = 3
BONUS_TIME_REWARD = 5
BONUS_VISUAL_DURATION = 5
BONUS_SCORE_MULTIPLIER = 2
BONUS_FLASH_DURATION = 0.18
HELL_DURATION = 7
BOMB_CHANCE = 0.1
BOMB_CHAIN_THRESHOLD = 5
BACKGROUND_PATH = Path(__file__).parent / "image" / "main_background.png"
HALL_BACKGROUND_PATH = Path(__file__).parent / "image" / "hall_background.png"
BOMB_IMAGE_PATH = Path(__file__).parent / "image" / "bomb.png"
APPLE_PATH = Path(__file__).parent / "image" / "apple.png"


class AppleGame:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("사과게임")
        self.root.resizable(False, False)

        self.background_image = self.load_background_image(BACKGROUND_PATH)
        self.bg_width = self.background_image.width()
        self.bg_height = self.background_image.height()
        self.hall_background_image = self.load_background_image(HALL_BACKGROUND_PATH)
        self.apple_image: tk.PhotoImage | None = None
        self.bomb_source_image: tk.PhotoImage | None = None
        self.bomb_image_cache: dict[tuple[int, int], tk.PhotoImage] = {}

        self.root.configure(bg="#f7e7b4")
        self.root.geometry(f"{self.bg_width}x{self.bg_height}")

        self.board_left = 0
        self.board_top = 0
        self.cell_size = 0
        self.board_width = 0
        self.board_height = 0
        self.hud_x = 0
        self.hud_top = 0
        self.hud_bottom = 0
        self.bar_width = 16

        self.screen_mode = "start"
        self.start_button_bounds: tuple[float, float, float, float] | None = None
        self.restart_button_bounds: tuple[float, float, float, float] | None = None
        self.overlay_restart_bounds: tuple[float, float, float, float] | None = None

        self.board: list[list[int | None]] = []
        self.selected: set[tuple[int, int]] = set()
        self.drag_start_point: tuple[float, float] | None = None
        self.drag_end_point: tuple[float, float] | None = None
        self.is_dragging = False
        self.score = 0
        self.remaining_time = TIME_LIMIT
        self.deadline_time = 0.0
        self.timer_job: str | None = None
        self.combo_success_times: list[float] = []
        self.bonus_active_until = 0.0
        self.bonus_flash_until = 0.0
        self.hell_active_until = 0.0
        self.total_bonus_activations = 0
        self.hell_positions: dict[tuple[int, int], tuple[float, float]] = {}
        self.hell_velocities: dict[tuple[int, int], tuple[float, float]] = {}
        self.hell_removed_cells: set[tuple[int, int]] = set()
        self.bomb_cells: set[tuple[int, int]] = set()
        self.triggered_bomb_count = 0
        self.bomb_effects: list[tuple[tuple[float, float, float, float], float, str, tuple[float, float] | None]] = []

        self.canvas = tk.Canvas(
            root,
            width=self.bg_width,
            height=self.bg_height,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.handle_drag)
        self.canvas.bind("<ButtonRelease-1>", self.end_drag)
        self.root.bind("r", lambda _event: self.begin_game())
        self.root.bind("<Escape>", lambda _event: self.clear_selection())

        self.calculate_layout()
        self.apple_image = self.load_apple_image()
        self.bomb_source_image = tk.PhotoImage(file=BOMB_IMAGE_PATH)
        self.show_start_screen()

    def load_background_image(self, path: Path) -> tk.PhotoImage:
        image = tk.PhotoImage(file=path)
        max_width = max(1200, self.root.winfo_screenwidth() - 120)
        max_height = max(800, self.root.winfo_screenheight() - 140)
        scale = max(
            1,
            math.ceil(image.width() / max_width),
            math.ceil(image.height() / max_height),
        )
        if scale > 1:
            image = image.subsample(scale, scale)
        return image

    def load_apple_image(self) -> tk.PhotoImage:
        image = tk.PhotoImage(file=APPLE_PATH)
        target_size = max(40, int(self.cell_size * 1.18))
        scale = max(
            1,
            math.ceil(image.width() / target_size),
            math.ceil(image.height() / target_size),
        )
        if scale > 1:
            image = image.subsample(scale, scale)
        return image

    def get_bomb_effect_image(self, width: float, height: float) -> tk.PhotoImage | None:
        if self.bomb_source_image is None:
            return None

        target_width = max(48, int(width))
        target_height = max(48, int(height))
        cache_key = (target_width, target_height)
        if cache_key in self.bomb_image_cache:
            return self.bomb_image_cache[cache_key]

        scale_x = max(1, math.ceil(self.bomb_source_image.width() / target_width))
        scale_y = max(1, math.ceil(self.bomb_source_image.height() / target_height))
        image = self.bomb_source_image.subsample(scale_x, scale_y)
        self.bomb_image_cache[cache_key] = image
        return image

    def calculate_layout(self) -> None:
        side_margin = int(self.bg_width * 0.035)
        top_margin = int(self.bg_height * 0.08)
        bottom_margin = int(self.bg_height * 0.08)
        hud_width = 88

        available_width = self.bg_width - side_margin * 2 - hud_width
        available_height = self.bg_height - top_margin - bottom_margin

        self.cell_size = min(
            (available_width - CELL_GAP * (COLS - 1)) // COLS,
            (available_height - CELL_GAP * (ROWS - 1)) // ROWS,
        )
        self.cell_size = max(self.cell_size, 42)

        self.board_width = COLS * self.cell_size + CELL_GAP * (COLS - 1)
        self.board_height = ROWS * self.cell_size + CELL_GAP * (ROWS - 1)
        self.board_left = side_margin + 8
        self.board_top = (self.bg_height - self.board_height) // 2

        self.hud_x = self.board_left + self.board_width + 38
        self.hud_top = self.board_top + 40
        self.hud_bottom = self.board_top + self.board_height - 12

    def cancel_timer(self) -> None:
        if self.timer_job is not None:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None

    def show_start_screen(self) -> None:
        self.cancel_timer()
        self.screen_mode = "start"
        self.is_dragging = False
        self.selected.clear()
        self.drag_start_point = None
        self.drag_end_point = None
        self.draw_start_screen()

    def begin_game(self) -> None:
        self.cancel_timer()
        self.screen_mode = "playing"
        self.board = [
            [random.randint(1, 9) for _ in range(COLS)]
            for _ in range(ROWS)
        ]
        self.initialize_bombs()
        self.selected.clear()
        self.drag_start_point = None
        self.drag_end_point = None
        self.is_dragging = False
        self.score = 0
        self.remaining_time = TIME_LIMIT
        self.deadline_time = time.time() + TIME_LIMIT
        self.combo_success_times.clear()
        self.bonus_active_until = 0.0
        self.bonus_flash_until = 0.0
        self.hell_active_until = 0.0
        self.total_bonus_activations = 0
        self.hell_removed_cells.clear()
        self.triggered_bomb_count = 0
        self.initialize_hell_motion()
        self.draw_board()
        self.tick()

    def tick(self) -> None:
        if self.screen_mode != "playing":
            return

        now = time.time()
        self.bomb_effects = [
            (bounds, until, phase, marker_center)
            for bounds, until, phase, marker_center in self.bomb_effects
            if until > now
        ]
        hell_active = self.is_hell_active()
        if hell_active:
            self.update_hell_motion(0.1)
            if self.is_dragging:
                self.update_selection_from_box()
        elif self.hell_removed_cells:
            self.finalize_hell_cleanup()
        self.remaining_time = max(0, int(math.ceil(self.deadline_time - now)))
        if self.remaining_time > 0:
            self.draw_board()
            self.timer_job = self.root.after(33 if hell_active else 100, self.tick)
            return

        self.timer_job = None
        self.remaining_time = 0
        self.is_dragging = False
        self.selected.clear()
        self.drag_start_point = None
        self.drag_end_point = None
        self.screen_mode = "game_over"
        self.draw_board()

    def is_bonus_active(self) -> bool:
        return self.screen_mode == "playing" and time.time() < self.bonus_active_until

    def is_bonus_flash_active(self) -> bool:
        return self.screen_mode == "playing" and time.time() < self.bonus_flash_until

    def is_hell_active(self) -> bool:
        return self.screen_mode == "playing" and time.time() < self.hell_active_until

    def current_sum(self) -> int:
        return sum(
            self.board[row][col]
            for row, col in self.selected
            if self.board[row][col] is not None
        )

    def initialize_bombs(self) -> None:
        cells = {
            (row, col)
            for row in range(ROWS)
            for col in range(COLS)
            if self.board[row][col] is not None
        }
        self.assign_bombs_for_cells(cells)

    def assign_bombs_for_cells(self, cells: set[tuple[int, int]]) -> None:
        valid_cells = [cell for cell in cells if self.board[cell[0]][cell[1]] is not None]
        for cell in cells:
            self.bomb_cells.discard(cell)
        if not valid_cells:
            return

        bomb_count = max(1, round(len(valid_cells) * BOMB_CHANCE))
        bomb_count = min(bomb_count, len(valid_cells))
        for cell in random.sample(valid_cells, bomb_count):
            self.bomb_cells.add(cell)

    def trigger_bombs(self, cells: set[tuple[int, int]]) -> None:
        bomb_targets = [cell for cell in cells if cell in self.bomb_cells]
        for bomb_row, bomb_col in bomb_targets:
            self.bomb_cells.discard((bomb_row, bomb_col))
            row_start = max(0, bomb_row - 1)
            row_end = min(ROWS - 1, bomb_row + 1)
            col_start = max(0, bomb_col - 1)
            col_end = min(COLS - 1, bomb_col + 1)
            affected_cells: set[tuple[int, int]] = set()
            area_x1, area_y1, _, _ = self.cell_bounds(row_start, col_start)
            _, _, area_x2, area_y2 = self.cell_bounds(row_end, col_end)
            marker_x, marker_y = self.apple_center(bomb_row, bomb_col)
            self.bomb_effects.append(
                ((area_x1, area_y1, area_x2, area_y2), time.time() + 0.22, "bomb_image", (marker_x, marker_y))
            )
            self.root.after(
                220,
                lambda rs=row_start, re=row_end, cs=col_start, ce=col_end, ax1=area_x1, ay1=area_y1, ax2=area_x2, ay2=area_y2, mx=marker_x, my=marker_y: self.finish_bomb_blast(
                    rs, re, cs, ce, ax1, ay1, ax2, ay2, mx, my
                ),
            )

        self.triggered_bomb_count += len(bomb_targets)
        if bomb_targets and self.triggered_bomb_count >= BOMB_CHAIN_THRESHOLD:
            self.triggered_bomb_count = 0
            self.trigger_global_bomb()

    def finish_bomb_blast(
        self,
        row_start: int,
        row_end: int,
        col_start: int,
        col_end: int,
        area_x1: float,
        area_y1: float,
        area_x2: float,
        area_y2: float,
        marker_x: float,
        marker_y: float,
    ) -> None:
        affected_cells: set[tuple[int, int]] = set()

        for row in range(row_start, row_end + 1):
            for col in range(col_start, col_end + 1):
                self.board[row][col] = random.randint(1, 9)
                affected_cells.add((row, col))
                if self.is_hell_active():
                    self.reset_hell_cell_motion(row, col)

        self.assign_bombs_for_cells(affected_cells)
        if self.screen_mode == "playing":
            self.draw_board()

    def trigger_global_bomb(self) -> None:
        self.bomb_effects.append(
            (
                (0, 0, self.bg_width, self.bg_height),
                time.time() + 0.28,
                "global_bomb_image",
                None,
            )
        )
        self.root.after(280, self.finish_global_bomb)

    def finish_global_bomb(self) -> None:
        alive_cells: set[tuple[int, int]] = set()
        for row in range(ROWS):
            for col in range(COLS):
                if self.board[row][col] is None:
                    continue
                self.board[row][col] = random.randint(1, 9)
                alive_cells.add((row, col))
                if self.is_hell_active():
                    self.reset_hell_cell_motion(row, col)
        self.assign_bombs_for_cells(alive_cells)
        if self.screen_mode == "playing":
            self.draw_board()

    def find_unique_ten_subset(
        self,
        cells: set[tuple[int, int]],
    ) -> list[tuple[int, int]] | None:
        candidates = [
            (cell, self.board[cell[0]][cell[1]])
            for cell in cells
            if self.board[cell[0]][cell[1]] is not None
        ]
        candidates.sort(key=lambda item: item[1])

        matches: list[list[tuple[int, int]]] = []

        def search(
            start_index: int,
            current_total: int,
            current_cells: list[tuple[int, int]],
        ) -> None:
            if len(matches) > 1:
                return
            if current_total == TARGET_SUM:
                matches.append(current_cells[:])
                return
            if current_total > TARGET_SUM:
                return

            for index in range(start_index, len(candidates)):
                cell, value = candidates[index]
                next_total = current_total + value
                if next_total > TARGET_SUM:
                    break
                current_cells.append(cell)
                search(index + 1, next_total, current_cells)
                current_cells.pop()

        search(0, 0, [])
        if len(matches) == 1:
            return matches[0]
        return None

    def point_in_rect(
        self,
        x: float,
        y: float,
        rect: tuple[float, float, float, float] | None,
    ) -> bool:
        if rect is None:
            return False
        x1, y1, x2, y2 = rect
        return x1 <= x <= x2 and y1 <= y <= y2

    def draw_start_screen(self) -> None:
        self.start_button_bounds = None
        self.restart_button_bounds = None
        self.overlay_restart_bounds = None

        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.background_image)
        self.canvas.create_rectangle(
            0,
            0,
            self.bg_width,
            self.bg_height,
            fill="#17324d",
            outline="",
            stipple="gray50",
        )

        panel_x1 = self.bg_width * 0.22
        panel_y1 = self.bg_height * 0.22
        panel_x2 = self.bg_width * 0.78
        panel_y2 = self.bg_height * 0.78
        self.create_round_rect(
            panel_x1,
            panel_y1,
            panel_x2,
            panel_y2,
            radius=36,
            fill="#fff8e7",
            outline="#ffb703",
            width=5,
        )

        self.canvas.create_text(
            self.bg_width / 2,
            self.bg_height * 0.36,
            text="사과게임",
            font=("Malgun Gothic", 38, "bold"),
            fill="#d9480f",
        )

        button_width = 210
        button_height = 56
        x1 = self.bg_width / 2 - button_width / 2
        y1 = self.bg_height * 0.58
        x2 = x1 + button_width
        y2 = y1 + button_height
        self.create_round_rect(
            x1,
            y1,
            x2,
            y2,
            radius=22,
            fill="#ffd166",
            outline="#f77f00",
            width=4,
        )
        self.canvas.create_text(
            self.bg_width / 2,
            y1 + button_height / 2 + 1,
            text="게임 시작",
            font=("Malgun Gothic", 18, "bold"),
            fill="#8d4b16",
        )
        self.start_button_bounds = (x1, y1, x2, y2)

    def draw_board(self) -> None:
        self.restart_button_bounds = None
        self.overlay_restart_bounds = None
        self.start_button_bounds = None

        self.canvas.delete("all")
        background = self.hall_background_image if self.is_hell_active() else self.background_image
        self.canvas.create_image(0, 0, anchor="nw", image=background)

        if self.is_hell_active():
            self.draw_hell_background()
        if self.is_bonus_active():
            self.draw_bonus_background()

        self.draw_board_panel()
        self.draw_bomb_effects()
        self.draw_selection_overlay()

        for row in range(ROWS):
            for col in range(COLS):
                value = self.board[row][col]
                if value is None:
                    continue
                self.draw_apple(row, col, value)

        self.draw_hud()

        if self.screen_mode == "game_over":
            self.draw_game_over_overlay()

    def draw_bonus_background(self) -> None:
        rainbow_colors = [
            "#ff0000",
            "#ff7f00",
            "#ffff00",
            "#00ff00",
            "#0000ff",
            "#000080",
            "#8b00ff",
        ]
        phase_index = int((time.time() / 0.05) % len(rainbow_colors))
        next_index = (phase_index + 1) % len(rainbow_colors)
        current_color = rainbow_colors[phase_index]
        next_color = rainbow_colors[next_index]

        self.canvas.create_rectangle(
            0,
            0,
            self.bg_width,
            self.bg_height,
            fill=current_color,
            outline="",
        )

        stripe_width = self.bg_width / 10
        stripe_offset = (time.time() * 2200) % (stripe_width * 2)
        for index in range(-1, 15):
            x1 = index * stripe_width - stripe_offset
            x2 = x1 + stripe_width
            self.canvas.create_rectangle(
                x1,
                0,
                x2,
                self.bg_height,
                fill=next_color,
                outline="",
            )

        pulse_height = self.bg_height / 5
        third_color = rainbow_colors[(phase_index + 2) % len(rainbow_colors)]
        pulse_offset = (time.time() * 1800) % (pulse_height * 2)
        for index in range(-1, 5):
            y1 = index * pulse_height - pulse_offset
            y2 = y1 + pulse_height
            self.canvas.create_rectangle(
                0,
                y1,
                self.bg_width,
                y2,
                fill=third_color,
                outline="",
            )

        self.canvas.create_rectangle(
            0,
            0,
            self.bg_width,
            self.bg_height,
            fill=next_color if phase_index % 2 == 0 else current_color,
            outline="",
        )

        flash_size = 24 + (phase_index % 4) * 12
        flash_points = [
            (0.06, 0.12),
            (0.12, 0.18),
            (0.19, 0.48),
            (0.24, 0.72),
            (0.33, 0.14),
            (0.41, 0.33),
            (0.52, 0.16),
            (0.58, 0.78),
            (0.67, 0.52),
            (0.74, 0.24),
            (0.81, 0.86),
            (0.88, 0.62),
            (0.93, 0.28),
        ]
        for px, py in flash_points:
            cx = self.bg_width * px
            cy = self.bg_height * py
            self.canvas.create_line(
                cx - flash_size,
                cy,
                cx + flash_size,
                cy,
                fill="#ffffff",
                width=5,
            )
            self.canvas.create_line(
                cx,
                cy - flash_size,
                cx,
                cy + flash_size,
                fill="#ffffff",
                width=5,
            )

        if self.is_bonus_flash_active():
            self.canvas.create_rectangle(
                0,
                0,
                self.bg_width,
                self.bg_height,
                fill="#ffffff",
                outline="",
            )

    def draw_hell_background(self) -> None:
        self.canvas.create_rectangle(
            0,
            0,
            self.bg_width,
            self.bg_height,
            fill="#2a0000",
            outline="",
            stipple="gray50",
        )

    def draw_board_panel(self) -> None:
        panel_pad = 18
        if self.is_hell_active() and self.is_bonus_active():
            panel_fill = "#fff4d9"
        elif self.is_hell_active():
            panel_fill = "#fff0f0"
        else:
            panel_fill = "#fff7ea" if self.is_bonus_active() else "#ffffff"
        self.canvas.create_rectangle(
            self.board_left - panel_pad,
            self.board_top - panel_pad,
            self.board_left + self.board_width + panel_pad,
            self.board_top + self.board_height + panel_pad,
            fill=panel_fill,
            outline="",
            stipple="gray50",
        )

    def draw_bomb_effects(self) -> None:
        for (x1, y1, x2, y2), until, phase, marker_center in self.bomb_effects:
            if phase == "global_bomb_image":
                bomb_image = self.get_bomb_effect_image(self.bg_width * 0.78, self.bg_height * 0.78)
                if bomb_image is not None:
                    self.canvas.create_rectangle(
                        0,
                        0,
                        self.bg_width,
                        self.bg_height,
                        fill="#000000",
                        outline="",
                        stipple="gray50",
                    )
                    self.canvas.create_image(
                        self.bg_width / 2,
                        self.bg_height / 2,
                        image=bomb_image,
                    )
                continue

            if phase != "bomb_image":
                continue

            self.canvas.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                fill="#000000",
                outline="",
                stipple="gray50",
            )
            bomb_image = self.get_bomb_effect_image(x2 - x1, y2 - y1)
            if bomb_image is not None:
                self.canvas.create_image(
                    (x1 + x2) / 2,
                    (y1 + y2) / 2,
                    image=bomb_image,
                )

    def draw_hud(self) -> None:
        rainbow_colors = [
            "#ff0000",
            "#ff7f00",
            "#ffff00",
            "#00ff00",
            "#0000ff",
            "#000080",
            "#8b00ff",
        ]
        bonus_color = rainbow_colors[int((time.time() / 0.05) % len(rainbow_colors))]
        if self.is_hell_active() and self.is_bonus_active():
            score_color = bonus_color
        elif self.is_hell_active():
            score_color = "#ff5757"
        else:
            score_color = "#ffef6e" if self.is_bonus_active() else "#14d814"
        self.canvas.create_text(
            self.hud_x + self.bar_width // 2,
            self.hud_top - 28,
            text=str(self.score),
            font=("Arial", 28, "bold"),
            fill=score_color,
        )

        self.canvas.create_rectangle(
            self.hud_x,
            self.hud_top,
            self.hud_x + self.bar_width,
            self.hud_bottom,
            outline=bonus_color if self.is_hell_active() and self.is_bonus_active() else ("#ff4242" if self.is_hell_active() else (bonus_color if self.is_bonus_active() else "#12da12")),
            width=2,
        )

        inner_pad = 2
        total_height = self.hud_bottom - self.hud_top - inner_pad * 2
        ratio = self.remaining_time / max(1, TIME_LIMIT)
        fill_height = max(0, int(total_height * min(1.0, ratio)))
        fill_top = self.hud_bottom - inner_pad - fill_height

        self.canvas.create_rectangle(
            self.hud_x + inner_pad,
            fill_top,
            self.hud_x + self.bar_width - inner_pad,
            self.hud_bottom - inner_pad,
            fill=bonus_color if self.is_hell_active() and self.is_bonus_active() else ("#ff2a2a" if self.is_hell_active() else (bonus_color if self.is_bonus_active() else "#11e311")),
            outline="",
        )

        self.draw_restart_button(
            self.hud_x - 26,
            self.hud_bottom + 18,
            74,
            32,
            small=True,
        )

    def draw_restart_button(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        *,
        small: bool,
    ) -> None:
        x1 = x
        y1 = y
        x2 = x + width
        y2 = y + height
        fill = "#fff7cc" if small else "#ffe082"
        outline = "#ff9f1c"
        text_color = "#8d4b16"
        radius = 12 if small else 18

        self.create_round_rect(
            x1,
            y1,
            x2,
            y2,
            radius=radius,
            fill=fill,
            outline=outline,
            width=3,
        )
        self.canvas.create_text(
            (x1 + x2) / 2,
            (y1 + y2) / 2 + 1,
            text="다시 하기",
            font=("Malgun Gothic", 9 if small else 14, "bold"),
            fill=text_color,
        )

        if small:
            self.restart_button_bounds = (x1, y1, x2, y2)
        else:
            self.overlay_restart_bounds = (x1, y1, x2, y2)

    def draw_game_over_overlay(self) -> None:
        self.canvas.create_rectangle(
            0,
            0,
            self.bg_width,
            self.bg_height,
            fill="#102a43",
            outline="",
            stipple="gray50",
        )
        panel_x1 = self.bg_width * 0.2
        panel_y1 = self.bg_height * 0.24
        panel_x2 = self.bg_width * 0.8
        panel_y2 = self.bg_height * 0.76
        self.create_round_rect(
            panel_x1,
            panel_y1,
            panel_x2,
            panel_y2,
            radius=30,
            fill="#fffef3",
            outline="#6ba9ff",
            width=5,
        )
        self.canvas.create_text(
            self.bg_width / 2,
            self.bg_height * 0.37,
            text="TIME OVER",
            font=("Arial", 34, "bold"),
            fill="#4c6fff",
        )
        self.canvas.create_text(
            self.bg_width / 2,
            self.bg_height * 0.5,
            text=str(self.score),
            font=("Arial", 92, "bold"),
            fill="#19c819",
        )
        self.canvas.create_text(
            self.bg_width / 2,
            self.bg_height * 0.61,
            text="FINAL SCORE",
            font=("Arial", 24, "bold"),
            fill="#3a4b66",
        )
        self.draw_restart_button(
            self.bg_width / 2 - 90,
            self.bg_height * 0.70,
            180,
            48,
            small=False,
        )

    def draw_apple(self, row: int, col: int, value: int) -> None:
        center_x, center_y = self.apple_center(row, col)
        x1 = center_x - self.cell_size / 2
        y1 = center_y - self.cell_size / 2
        x2 = center_x + self.cell_size / 2
        y2 = center_y + self.cell_size / 2

        if (row, col) in self.selected:
            self.draw_selected_apple_backplate(x1, y1, x2, y2)

        if self.apple_image is not None:
            self.canvas.create_image(center_x, center_y, image=self.apple_image)

        self.canvas.create_text(
            center_x,
            center_y + 2,
            text=str(value),
            font=("Arial", max(18, self.cell_size // 2), "bold"),
            fill="white",
        )

    def draw_selected_apple_backplate(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
    ) -> None:
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2 + 1
        radius = self.cell_size * 0.34
        self.canvas.create_oval(
            center_x - radius,
            center_y - radius,
            center_x + radius,
            center_y + radius,
            fill="#ff4d4d",
            outline="",
            stipple="gray50",
        )

    def create_round_rect(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        radius: float,
        **kwargs,
    ) -> None:
        radius = max(2, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
        points = [
            x1 + radius, y1,
            x2 - radius, y1,
            x2, y1,
            x2, y1 + radius,
            x2, y2 - radius,
            x2, y2,
            x2 - radius, y2,
            x1 + radius, y2,
            x1, y2,
            x1, y2 - radius,
            x1, y1 + radius,
            x1, y1,
        ]
        self.canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)

    def draw_selection_overlay(self) -> None:
        if self.drag_start_point is None or self.drag_end_point is None:
            return

        x1, y1, x2, y2 = self.drag_rect_bounds()
        self.create_round_rect(
            x1,
            y1,
            x2,
            y2,
            radius=18,
            fill="#ffd36b",
            stipple="gray50",
        )
        self.create_round_rect(
            x1,
            y1,
            x2,
            y2,
            radius=18,
            outline="#6ba9ff",
            width=4,
            fill="",
        )

    def drag_rect_bounds(self) -> tuple[float, float, float, float]:
        assert self.drag_start_point is not None and self.drag_end_point is not None
        start_x, start_y = self.drag_start_point
        end_x, end_y = self.drag_end_point
        return (
            min(start_x, end_x),
            min(start_y, end_y),
            max(start_x, end_x),
            max(start_y, end_y),
        )

    def cell_bounds(self, row: int, col: int) -> tuple[int, int, int, int]:
        x1 = self.board_left + col * (self.cell_size + CELL_GAP)
        y1 = self.board_top + row * (self.cell_size + CELL_GAP)
        x2 = x1 + self.cell_size
        y2 = y1 + self.cell_size
        return x1, y1, x2, y2

    def apple_center(self, row: int, col: int) -> tuple[float, float]:
        key = (row, col)
        if self.is_hell_active() and key in self.hell_positions:
            return self.hell_positions[key]
        x1, y1, x2, y2 = self.cell_bounds(row, col)
        return (x1 + x2) / 2, (y1 + y2) / 2

    def initialize_hell_motion(self) -> None:
        self.hell_positions.clear()
        self.hell_velocities.clear()
        min_speed = max(0.00363, self.cell_size * 0.00726)
        max_speed = max(0.00968, self.cell_size * 0.01452)
        for row in range(ROWS):
            for col in range(COLS):
                center_x, center_y = self.apple_center_from_cell(row, col)
                angle = random.uniform(0, math.tau)
                speed = random.uniform(min_speed, max_speed)
                self.hell_positions[(row, col)] = (center_x, center_y)
                self.hell_velocities[(row, col)] = (
                    math.cos(angle) * speed,
                    math.sin(angle) * speed,
                )

    def reset_hell_cell_motion(self, row: int, col: int) -> None:
        if self.board[row][col] is None:
            self.hell_positions.pop((row, col), None)
            self.hell_velocities.pop((row, col), None)
            return

        self.hell_positions[(row, col)] = self.apple_center_from_cell(row, col)
        angle = random.uniform(0, math.tau)
        speed = random.uniform(
            max(0.00363, self.cell_size * 0.00726),
            max(0.00968, self.cell_size * 0.01452),
        )
        self.hell_velocities[(row, col)] = (
            math.cos(angle) * speed,
            math.sin(angle) * speed,
        )

    def apple_center_from_cell(self, row: int, col: int) -> tuple[float, float]:
        x1, y1, x2, y2 = self.cell_bounds(row, col)
        return (x1 + x2) / 2, (y1 + y2) / 2

    def update_hell_motion(self, dt: float) -> None:
        radius = self.cell_size * 0.42
        min_x = self.board_left + radius
        max_x = self.board_left + self.board_width - radius
        min_y = self.board_top + radius
        max_y = self.board_top + self.board_height - radius

        for row in range(ROWS):
            for col in range(COLS):
                if self.board[row][col] is None:
                    continue
                key = (row, col)
                x, y = self.hell_positions.get(key, self.apple_center_from_cell(row, col))
                vx, vy = self.hell_velocities.get(key, (0.0, 0.0))
                next_x = x + vx * dt * 12.1
                next_y = y + vy * dt * 12.1

                if next_x <= min_x or next_x >= max_x:
                    vx *= -1
                    next_x = min(max(next_x, min_x), max_x)
                if next_y <= min_y or next_y >= max_y:
                    vy *= -1
                    next_y = min(max(next_y, min_y), max_y)

                self.hell_positions[key] = (next_x, next_y)
                self.hell_velocities[key] = (vx, vy)

    def point_in_board(self, x: float, y: float) -> bool:
        return (
            self.board_left <= x <= self.board_left + self.board_width
            and self.board_top <= y <= self.board_top + self.board_height
        )

    def clamp_to_board(self, x: float, y: float) -> tuple[float, float]:
        clamped_x = min(max(x, self.board_left), self.board_left + self.board_width)
        clamped_y = min(max(y, self.board_top), self.board_top + self.board_height)
        return clamped_x, clamped_y

    def update_selection_from_box(self) -> None:
        self.selected.clear()
        if self.drag_start_point is None or self.drag_end_point is None:
            return

        x1, y1, x2, y2 = self.drag_rect_bounds()
        for row in range(ROWS):
            for col in range(COLS):
                value = self.board[row][col]
                if value is None:
                    continue
                center_x, center_y = self.apple_center(row, col)
                if x1 <= center_x <= x2 and y1 <= center_y <= y2:
                    self.selected.add((row, col))

        immediate_bombs = self.selected & self.bomb_cells
        if immediate_bombs:
            self.trigger_bombs(immediate_bombs)
            self.selected.clear()
            for row in range(ROWS):
                for col in range(COLS):
                    value = self.board[row][col]
                    if value is None:
                        continue
                    center_x, center_y = self.apple_center(row, col)
                    if x1 <= center_x <= x2 and y1 <= center_y <= y2:
                        self.selected.add((row, col))

    def start_drag(self, event: tk.Event) -> None:
        if self.screen_mode == "start":
            if self.point_in_rect(event.x, event.y, self.start_button_bounds):
                self.begin_game()
            return

        if self.point_in_rect(event.x, event.y, self.overlay_restart_bounds):
            self.show_start_screen()
            return
        if self.point_in_rect(event.x, event.y, self.restart_button_bounds):
            self.show_start_screen()
            return

        if self.screen_mode != "playing" or self.remaining_time <= 0:
            return
        if not self.point_in_board(event.x, event.y):
            self.is_dragging = False
            return

        self.is_dragging = True
        self.drag_start_point = self.clamp_to_board(event.x, event.y)
        self.drag_end_point = self.drag_start_point
        self.update_selection_from_box()
        self.draw_board()

    def handle_drag(self, event: tk.Event) -> None:
        if not self.is_dragging or self.drag_start_point is None or self.screen_mode != "playing":
            return

        self.drag_end_point = self.clamp_to_board(event.x, event.y)
        self.update_selection_from_box()
        self.draw_board()

    def end_drag(self, event: tk.Event) -> None:
        if not self.is_dragging or self.screen_mode != "playing":
            return

        self.drag_end_point = self.clamp_to_board(event.x, event.y)
        self.update_selection_from_box()
        self.is_dragging = False

        if self.selected:
            if self.is_hell_active():
                matched_cells = self.find_unique_ten_subset(self.selected)
                if matched_cells is not None:
                    self.remove_selected(set(matched_cells))
            elif self.current_sum() == TARGET_SUM:
                self.remove_selected()

        self.drag_start_point = None
        self.drag_end_point = None
        self.selected.clear()
        self.draw_board()

    def remove_selected(self, cells: set[tuple[int, int]] | None = None) -> None:
        target_cells = cells if cells is not None else set(self.selected)
        removed_count = len(target_cells)
        if self.is_hell_active():
            self.hell_removed_cells.update(target_cells)
        for row, col in target_cells:
            self.board[row][col] = None
            self.bomb_cells.discard((row, col))
            self.hell_positions.pop((row, col), None)
            self.hell_velocities.pop((row, col), None)

        gained_score = removed_count * (BONUS_SCORE_MULTIPLIER if self.is_bonus_active() else 1)
        self.score += gained_score
        now = time.time()
        self.combo_success_times.append(now)
        self.combo_success_times = [
            success_time
            for success_time in self.combo_success_times
            if now - success_time <= BONUS_TRIGGER_WINDOW
        ]

        if len(self.combo_success_times) >= BONUS_TRIGGER_COUNT:
            self.activate_bonus_time(now)

    def activate_bonus_time(self, now: float) -> None:
        self.total_bonus_activations += 1
        if self.total_bonus_activations >= 3:
            self.activate_hell_time(now)
            self.combo_success_times.clear()
            return

        self.deadline_time += BONUS_TIME_REWARD
        self.remaining_time = max(0, int(math.ceil(self.deadline_time - now)))
        self.bonus_active_until = max(self.bonus_active_until, now + BONUS_VISUAL_DURATION)
        self.bonus_flash_until = now + BONUS_FLASH_DURATION
        self.combo_success_times.clear()

    def activate_hell_time(self, now: float) -> None:
        self.bonus_flash_until = now + BONUS_FLASH_DURATION
        self.hell_active_until = max(self.hell_active_until, now + HELL_DURATION)
        self.total_bonus_activations = 0
        self.hell_removed_cells.clear()
        alive_cells = [
            (row, col)
            for row in range(ROWS)
            for col in range(COLS)
            if self.board[row][col] is not None
        ]
        for row, col in alive_cells:
            center_x, center_y = self.apple_center_from_cell(row, col)
            self.hell_positions[(row, col)] = (
                random.uniform(self.board_left + self.cell_size * 0.5, self.board_left + self.board_width - self.cell_size * 0.5),
                random.uniform(self.board_top + self.cell_size * 0.5, self.board_top + self.board_height - self.cell_size * 0.5),
            )
            angle = random.uniform(0, math.tau)
            speed = random.uniform(
                max(0.00363, self.cell_size * 0.00726),
                max(0.00968, self.cell_size * 0.01452),
            )
            self.hell_velocities[(row, col)] = (
                math.cos(angle) * speed,
                math.sin(angle) * speed,
            )

    def finalize_hell_cleanup(self) -> None:
        for row, col in self.hell_removed_cells:
            self.board[row][col] = None
            self.bomb_cells.discard((row, col))
            self.hell_positions.pop((row, col), None)
            self.hell_velocities.pop((row, col), None)
        self.hell_removed_cells.clear()

    def clear_selection(self) -> None:
        self.selected.clear()
        self.drag_start_point = None
        self.drag_end_point = None
        self.is_dragging = False
        if self.screen_mode == "playing":
            self.draw_board()


def main() -> None:
    root = tk.Tk()
    AppleGame(root)
    root.mainloop()


if __name__ == "__main__":
    main()
