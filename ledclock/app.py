"""Main LED Clock application."""

import logging
import time
from datetime import datetime

from .config import ClockSettings
from .core.font_loader import FontLoader, FontSet
from .core.text_renderer import TextRenderer
from .features.time_display import MorphingClock, format_time
from .features.date_display import format_date
from .features.display_manager import TempHumidityDisplayManager
from .features.header_rotation_manager import HeaderRotationManager
from .features.notifications import NotificationManager
from .features.weather_display import WeatherDisplay
from .features.smart_weather_display import SmartWeatherDisplay

from .components.display import Display, create_matrix
from .components.animations import Animations
from .components.events import Events
from .components.brightness import BrightnessManager
from .components.sound import SoundManager
from .components.network import NetworkManager
from .features.sensors.sht3x_sensor import SHT3XSensor
from .features.notifications import NotificationType
from .core.layout import HEADER_AREA, DATE_AREA, NOTIF_AREA, TIME_CLEAN_AREA, DISPLAY_WIDTH, clear_rect
from .core.network import NetworkStatus
from .core.ambient_colors import get_ambient_time_color_now, get_ambient_date_color_from_time
from rgbmatrix import graphics


class LEDClock:
    """Core LED clock engine."""

    def __init__(self, settings: ClockSettings, rtc_manager=None) -> None:
        self.settings = settings
        self.rtc_manager = rtc_manager
        self.matrix = create_matrix(settings)
        self.text_renderer = TextRenderer(self.matrix, self.settings)

        # Consolidated font storage — replaces 10+ individual font/metrics vars
        self.fonts = FontSet()
        # Tracks the last-loaded font name per slot to avoid redundant reloads
        self._font_tracker = {
            "time": "", "date": "", "temperature": "", "humidity": "", "notification": "",
        }

        self.time_color = None
        self.date_color = None
        self._current_time_color = None
        self._current_date_color = None

        flash_color = graphics.Color(
            self.settings.morph_flash_r,
            self.settings.morph_flash_g,
            self.settings.morph_flash_b
        )
        self.morphing_clock = MorphingClock(
            self.matrix.width,
            self.matrix.height,
            stroke_width=self.settings.morph_stroke_width,
            anim_speed=self.settings.morph_speed,
            flash_enabled=self.settings.morph_flash_enabled,
        )
        self.morphing_clock.flash_color = flash_color

        self.header_rotation_manager = HeaderRotationManager()
        self.display_manager = TempHumidityDisplayManager(self.matrix, self.text_renderer)
        self.weather_display = WeatherDisplay(self.matrix, self.text_renderer, None, None)
        self.smart_weather_display = None
        self._last_header_display_type = None
        self._last_smart_weather_index = None

        self.notification_manager = NotificationManager(
            self.matrix,
            self.text_renderer,
            self.fonts.notification.font,
            self.fonts.notification.metrics,
        )
        self.notification_manager.settings = self.settings

        self.sound_manager = SoundManager(self.settings)
        self.animations = Animations(self.matrix, self.text_renderer,
                                     self.settings, self.sound_manager.buzzer,
                                     self.morphing_clock)
        self.display = Display(self.matrix, self.settings, self.text_renderer)
        self.events = Events(self.settings, self.notification_manager,
                             self.text_renderer, self.fonts.notification.font)
        self.brightness_manager = BrightnessManager(self.matrix, self.settings,
                                                    self.notification_manager)
        self.network_manager = NetworkManager(self.notification_manager,
                                              self.sound_manager.buzzer)

        # Initialize SHT3X indoor sensor
        self.sht3x_sensor = SHT3XSensor(use_dummy=False)
        self._last_sht3x_error = None
        logging.info("SHT3X indoor sensor initialized")

        self._load_fonts_and_colors()

        if self.fonts.temperature.font and self.fonts.temperature.metrics:
            self.smart_weather_display = SmartWeatherDisplay(
                self.matrix,
                self.text_renderer,
                self.fonts.temperature.font,
                self.fonts.temperature.metrics,
            )
            self.header_rotation_manager.smart_weather_display = self.smart_weather_display
            logging.info("Smart weather display initialized")

    def _is_sleep_mode_active(self, now) -> bool:
        """Check if sleep mode should be active based on settings and conditions."""
        if self.settings.sleep_mode_enabled:
            if 0 <= now.hour < 5:
                return True

        if self.settings.sleep_mode_auto_lux:
            current_lux = self.brightness_manager.bh1750_sensor.get_light_level()
            if current_lux <= self.settings.sleep_mode_lux_threshold:
                return True

        return False

    def _load_fonts_and_colors(self):
        """Load fonts and colors based on current settings."""
        if self.settings.time_font != "morphing":
            if self._font_tracker["time"] != self.settings.time_font:
                clear_rect(self.matrix, TIME_CLEAN_AREA)
                self.fonts.time.font = FontLoader.load_font(self.settings.time_font)
                self.fonts.time.metrics = FontLoader.get_font_metrics(self.settings.time_font)
                self._font_tracker["time"] = self.settings.time_font
        else:
            if self._font_tracker["time"] != "morphing":
                clear_rect(self.matrix, TIME_CLEAN_AREA)
            self._font_tracker["time"] = "morphing"
            if hasattr(self, 'morphing_clock'):
                if self.morphing_clock.stroke_width != self.settings.morph_stroke_width:
                    clear_rect(self.matrix, TIME_CLEAN_AREA)
                    self.morphing_clock.set_stroke_width(self.settings.morph_stroke_width)
                if self.morphing_clock.anim_speed != self.settings.morph_speed:
                    self.morphing_clock.set_anim_speed(self.settings.morph_speed)
                if self.morphing_clock.flash_enabled != self.settings.morph_flash_enabled:
                    self.morphing_clock.set_flash_enabled(self.settings.morph_flash_enabled)
                self.morphing_clock.set_flash_color(graphics.Color(
                    self.settings.morph_flash_r,
                    self.settings.morph_flash_g,
                    self.settings.morph_flash_b,
                ))

        if self._font_tracker["date"] != self.settings.date_font:
            clear_rect(self.matrix, DATE_AREA)
            self.fonts.date.font = FontLoader.load_font(self.settings.date_font)
            self.fonts.date.metrics = FontLoader.get_font_metrics(self.settings.date_font)
            self._font_tracker["date"] = self.settings.date_font

        if self._font_tracker["temperature"] != self.settings.temp_humidity_font:
            self.display_manager.clear_temperature_area()
            self.display_manager.clear_humidity_area()
            self.fonts.temperature.font = FontLoader.load_font(self.settings.temp_humidity_font)
            self.fonts.temperature.metrics = FontLoader.get_font_metrics(self.settings.temp_humidity_font)
            # Humidity shares the same font as temperature
            self.fonts.humidity.font = self.fonts.temperature.font
            self.fonts.humidity.metrics = self.fonts.temperature.metrics
            self._font_tracker["temperature"] = self.settings.temp_humidity_font
            self._font_tracker["humidity"] = self.settings.temp_humidity_font
            if self.smart_weather_display:
                self.smart_weather_display.font = self.fonts.temperature.font
                self.smart_weather_display.font_metrics = self.fonts.temperature.metrics
                self.smart_weather_display.reset_cycle()

        if self.settings.time_ambient_mode:
            time_color_tuple = get_ambient_time_color_now()
        else:
            time_color_tuple = (self.settings.time_color_r,
                                self.settings.time_color_g,
                                self.settings.time_color_b)

        if self.settings.date_ambient_mode:
            date_color_tuple = get_ambient_date_color_from_time(time_color_tuple)
        else:
            date_color_tuple = (self.settings.date_color_r,
                                self.settings.date_color_g,
                                self.settings.date_color_b)

        if self._current_time_color != time_color_tuple:
            self.time_color = graphics.Color(*time_color_tuple)
            self._current_time_color = time_color_tuple

        if self._current_date_color != date_color_tuple:
            self.date_color = graphics.Color(*date_color_tuple)
            self._current_date_color = date_color_tuple

        if self.weather_display is not None:
            if self.fonts.temperature.font and self.fonts.temperature.metrics:
                self.weather_display.set_font(
                    self.fonts.temperature.font, self.fonts.temperature.metrics
                )
            self.weather_display.set_color(
                getattr(self.settings, "weather_color_r", 200),
                getattr(self.settings, "weather_color_g", 200),
                getattr(self.settings, "weather_color_b", 200),
            )

        if self._font_tracker["notification"] != self.settings.notification_font:
            self.fonts.notification.font = FontLoader.load_font(self.settings.notification_font)
            self.fonts.notification.metrics = FontLoader.get_font_metrics(self.settings.notification_font)
            self._font_tracker["notification"] = self.settings.notification_font
            if hasattr(self, 'notification_manager'):
                self.notification_manager.status_font = self.fonts.notification.font
                self.notification_manager.status_font_metrics = self.fonts.notification.metrics
                if hasattr(self.notification_manager, 'display'):
                    self.notification_manager.display.status_font = self.fonts.notification.font
                    self.notification_manager.display.status_font_metrics = self.fonts.notification.metrics

    def _compute_date_offset(self, date_str, date_offset, direction,
                             date_scroll_start_time, date_scroll_base_speed,
                             refresh_seconds):
        """Calculate scroll offset for date text.

        Returns updated (date_offset, direction) tuple.
        """
        date_width = self.text_renderer.measure_text_width(date_str, self.fonts.date.font)
        display_width = DATE_AREA.width
        overflow = max(0, date_width - display_width)

        if overflow > 0 and self.settings.global_scroll_speed > 0:
            scroll_speed = date_scroll_base_speed * self.settings.global_scroll_speed
            if self.settings.date_scroll_direction == "left":
                elapsed = time.time() - date_scroll_start_time
                total_distance = overflow
                # Offset by display_width so text starts visible (not off-screen)
                scroll_position = (elapsed * scroll_speed + display_width) % (total_distance + display_width)
                if scroll_position < display_width:
                    date_offset = display_width - scroll_position
                else:
                    date_offset = -(scroll_position - display_width)
            else:
                step = scroll_speed * refresh_seconds
                date_offset += direction * step
                if date_offset <= -overflow or date_offset >= 0:
                    direction *= -1
                    date_offset = max(-overflow, min(0, date_offset))
        else:
            date_offset = 0

        return date_offset, direction

    def _update_sleep_brightness(self, sleep_mode_active):
        """Apply sleep mode brightness with smooth transition."""
        self.brightness_manager.set_sleep_mode(
            sleep_mode_active,
            self.settings.sleep_mode_brightness,
            self.settings.sleep_mode_transition_speed,
        )
        self.brightness_manager.update(self.settings.sleep_mode_transition_speed)

    def _update_indoor_sensor(self):
        """Read SHT3X indoor sensor and queue notifications on error/recovery."""
        if not self.sht3x_sensor or not self.settings.show_indoor_data:
            return

        indoor_temp, indoor_humidity = self.sht3x_sensor.get_temperature_humidity()
        self.settings.indoor_temperature = indoor_temp + self.settings.indoor_temp_offset
        self.settings.indoor_humidity = indoor_humidity + self.settings.indoor_humidity_offset

        if self.sht3x_sensor.error_message:
            if self.sht3x_sensor.error_message != self._last_sht3x_error:
                self.notification_manager.queue_notification(
                    f"Indoor Sensor: {self.sht3x_sensor.error_message}",
                    NotificationType.WARNING, duration=5.0, priority=6,
                )
                self._last_sht3x_error = self.sht3x_sensor.error_message
        else:
            if self._last_sht3x_error is not None:
                self.notification_manager.queue_notification(
                    "Indoor Sensor: Recovered",
                    NotificationType.SUCCESS, duration=3.0, priority=6,
                )
                self._last_sht3x_error = None

    def _update_rtc(self):
        """Synchronize RTC if available and network is connected."""
        if not self.rtc_manager:
            return
        network_status = self.network_manager.get_current_status()
        has_internet = (network_status == NetworkStatus.CONNECTED)
        self.rtc_manager.update(has_internet)

    def _update_notification_dim_color(self):
        """Set notification dim color based on time color brightness."""
        if self.time_color is None:
            return
        dim_percent = getattr(self.settings, "notif_dim_percent", 10)
        dim_percent = max(0, min(50, dim_percent))
        scale = (100 - dim_percent) / 100.0
        dim_r = int(self.time_color.red * scale)
        dim_g = int(self.time_color.green * scale)
        dim_b = int(self.time_color.blue * scale)
        self.notification_manager.persistent_status_color = (dim_r, dim_g, dim_b)

    def _render_frame(self, now, time_str, date_str, date_offset, sleep_mode_active):
        """Draw the current frame — sleep mode shows only time."""
        if sleep_mode_active:
            clear_rect(self.matrix, HEADER_AREA)
            clear_rect(self.matrix, DATE_AREA)
            clear_rect(self.matrix, NOTIF_AREA)
            self.display.draw_time_only(now, time_str, self.fonts.time.font,
                                        self.fonts.time.metrics, self.time_color,
                                        self.morphing_clock)
        else:
            self._draw_header(now)
            self.display.draw_time_and_date(
                now, time_str, date_str, date_offset,
                self.fonts.time.font, self.fonts.time.metrics, self.time_color,
                self.fonts.date.font, self.fonts.date.metrics, self.date_color,
                self.morphing_clock,
            )
            self.notification_manager.draw(
                settings_updated_at=getattr(self.settings, "last_updated_at", 0.0),
            )

    def run(self, refresh_seconds: float = 0.1) -> None:
        """Main render loop."""
        try:
            self.animations.run_startup_animation(
                self.fonts.time.font, self.fonts.time.metrics, self.time_color,
                self.fonts.date.font, self.fonts.date.metrics,
            )
            self.notification_manager.show_welcome_message()
            self.network_manager.start()

            print("Press CTRL-C to stop.")
            date_offset = 0
            direction = -1
            date_scroll_start_time = time.time()
            date_scroll_base_speed = 30.0
            last_settings_update = 0.0

            while True:
                try:
                    now = datetime.now()
                    time_str = format_time(now, self.settings.show_seconds, self.settings.use_24h)
                    date_str = format_date(now, self.settings.date_format)

                    date_offset, direction = self._compute_date_offset(
                        date_str, date_offset, direction,
                        date_scroll_start_time, date_scroll_base_speed, refresh_seconds,
                    )

                    sleep_mode_active = self._is_sleep_mode_active(now)
                    self._update_sleep_brightness(sleep_mode_active)
                    self._update_indoor_sensor()
                    self._update_rtc()

                    current_settings_update = getattr(self.settings, "last_updated_at", 0.0)
                    if current_settings_update != last_settings_update:
                        self._load_fonts_and_colors()
                        last_settings_update = current_settings_update

                    self.sound_manager.update_buzzer_state()
                    self._update_notification_dim_color()
                    self.events.update()
                    self.sound_manager.update(now)

                    self._render_frame(now, time_str, date_str, date_offset, sleep_mode_active)
                except Exception as e:
                    logging.error(f"Frame render error: {e}", exc_info=True)

                time.sleep(refresh_seconds)
        except KeyboardInterrupt:
            self.cleanup()

    def _draw_header(self, now):
        """Draw the header content (weather, temp, etc.)."""
        settings_updated_at = getattr(self.settings, "last_updated_at", 0.0)
        display_type, transition_progress = self.header_rotation_manager.update(self.settings)

        header_changed = False
        current_smart_index = None
        if (display_type == 'smart_weather'
                and self.smart_weather_display
                and self.smart_weather_display._cached_display_items):
            current_smart_index = (
                self.smart_weather_display._current_cycle
                % len(self.smart_weather_display._cached_display_items)
            )

        if display_type != self._last_header_display_type:
            header_changed = True
        elif display_type == 'smart_weather' and current_smart_index != self._last_smart_weather_index:
            header_changed = True

        if display_type:
            if transition_progress >= 0:
                clear_rect(self.matrix, HEADER_AREA)
                if display_type == 'weather':
                    status_text = getattr(self.settings, "weather_text", "Sunny")
                    self.weather_display.draw(status_text, settings_updated_at=settings_updated_at)
                elif display_type == 'temperature':
                    self.display_manager.draw_temperature(
                        self.settings,
                        self.fonts.temperature.font,
                        self.fonts.temperature.metrics,
                    )
                elif display_type == 'humidity':
                    self.display_manager.draw_humidity(
                        self.settings,
                        self.fonts.humidity.font,
                        self.fonts.humidity.metrics,
                    )
                elif display_type == 'smart_weather':
                    if self.smart_weather_display:
                        weather_color_tuple = (
                            getattr(self.settings, "weather_color_r", 200),
                            getattr(self.settings, "weather_color_g", 200),
                            getattr(self.settings, "weather_color_b", 200),
                        )
                        self.smart_weather_display.draw(self.settings, HEADER_AREA, weather_color_tuple)
            else:
                if display_type == 'smart_weather':
                    if self.smart_weather_display:
                        weather_color_tuple = (
                            getattr(self.settings, "weather_color_r", 200),
                            getattr(self.settings, "weather_color_g", 200),
                            getattr(self.settings, "weather_color_b", 200),
                        )
                        self.smart_weather_display.draw(self.settings, HEADER_AREA, weather_color_tuple)
                elif header_changed:
                    clear_rect(self.matrix, HEADER_AREA)
                    if display_type == 'weather':
                        status_text = getattr(self.settings, "weather_text", "Sunny")
                        self.weather_display.draw(status_text, settings_updated_at=settings_updated_at)
                    elif display_type == 'temperature':
                        self.display_manager.draw_temperature(
                            self.settings,
                            self.fonts.temperature.font,
                            self.fonts.temperature.metrics,
                        )
                    elif display_type == 'humidity':
                        self.display_manager.draw_humidity(
                            self.settings,
                            self.fonts.humidity.font,
                            self.fonts.humidity.metrics,
                        )
        else:
            if self._last_header_display_type is not None:
                clear_rect(self.matrix, HEADER_AREA)

        self._last_header_display_type = display_type
        self._last_smart_weather_index = current_smart_index

        # Draw subtle separator line between header and time band (row 13)
        # Only redraw when header content actually changes, not every frame
        if header_changed or transition_progress >= 0:
            separator_y = 13
            separator_brightness = 8
            for x in range(0, DISPLAY_WIDTH):
                self.matrix.SetPixel(x, separator_y, separator_brightness,
                                    separator_brightness, separator_brightness)

    def cleanup(self) -> None:
        """Clear the matrix and perform any future cleanup actions."""
        self.matrix.Clear()
        self.network_manager.stop()
        self.brightness_manager.bh1750_sensor.cleanup()
        self.sound_manager.cleanup()
        if self.sht3x_sensor:
            self.sht3x_sensor.cleanup()
            logging.info("SHT3X sensor cleaned up")
