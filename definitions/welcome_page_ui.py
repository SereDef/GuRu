from shiny import ui
from shinywidgets import output_widget

from faicons import icon_svg

from definitions.terms_and_styles import banner_panel
from definitions.welcome_page_backend import SUBJECT_COLORS

page_id = 'welcome'

# The detail panel is a right-hand sidebar that starts closed: it opens only when a
# pill is clicked (welcome_page_server._on_click -> ui.update_sidebar) and is closed
# again by the cross in its header.
PANEL_ID = 'tl_panel'


def _swatch(label, color):
    return ui.tags.span(
        ui.tags.span(class_='tl-dot', style=f'background:{color};'),
        label, class_='tl-legend-item')


def _legend():
    """Colour key, cohort key and the zoom controls."""
    return ui.div(
        ui.div(
            ui.tags.span('REPORTER', class_='tl-legend-title'),
            *[_swatch(name, color) for name, color in SUBJECT_COLORS.items()],
            class_='tl-legend-group'),
        ui.div(
            ui.tags.span(ui.tags.span(class_='tl-pill-solid'), 'Full cohort',
                         class_='tl-legend-item'),
            ui.tags.span(ui.tags.span(class_='tl-pill-hatch'), 'Subsample',
                         class_='tl-legend-item'),
            ui.tags.span(ui.tags.span(class_='tl-pill-noage'), 'Age not found',
                         class_='tl-legend-item'),
            class_='tl-legend-group'),
        ui.div(
            ui.tags.span(icon_svg('up-right-and-down-left-from-center'),
                         ' Drag across the timeline to zoom',
                         class_='tl-legend-hint'),
            ui.input_action_button('tl_reset', 'Reset',
                                   icon=icon_svg('rotate-right'),
                                   class_='btn-sm tl-reset-btn'),
            class_='tl-legend-group tl-legend-right'),
        class_='tl-legend')


def welcome_page(tab_name):

    return ui.nav_panel(
        ' Welcome!',

        banner_panel,

        ui.div(
            ui.div(
                ui.h3('The Generation R timeline', class_='tl-title'),
                ui.p('Click a wave to inspect its metadata and associated files.',
                     class_='tl-subtitle'),
                class_='tl-header-left'),
            ui.div(
                ui.tags.span('TIMELINE AXIS', class_='tl-axis-label'),
                ui.tags.strong('Age of child (years)'),
                class_='tl-header-right'),
            class_='tl-header'),

        _legend(),

        ui.layout_sidebar(
            ui.sidebar(
                ui.div(
                    ui.input_action_link('tl_close', '✕', class_='tl-close',
                                         title='Close this panel'),
                    class_='tl-close-row'),
                ui.output_ui('wave_panel'),
                id=PANEL_ID, position='right', open='closed', width=360,
                title=None, class_='tl-detail-sidebar'),
            output_widget('timeline'),
            class_='tl-card'),

        ui.output_ui('overlap_basket'),

        icon=icon_svg('gamepad'),
        value=tab_name)
