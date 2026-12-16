from shiny import reactive, render, ui
from shinywidgets import render_widget

import plotly.graph_objects as go

from definitions.welcome_page_backend import (
    AXIS_MAX, AXIS_MIN, SUBJECT_COLORS, load_timeline, make_timeline, wave_detail,
)
from definitions.welcome_page_ui import PANEL_ID

TIMELINE = load_timeline()


def _field(label, value):
    return ui.div(ui.div(label, class_='tl-field-label'),
                  ui.div(value, class_='tl-field-value'),
                  class_='tl-field')


def _empty_panel():
    return ui.div(
        ui.div('Select a wave', class_='tl-empty-title'),
        ui.p('Click any pill on the timeline to see its metadata, the files it '
             'contains and the ages it was measured at.', class_='tl-empty-text'),
        class_='tl-empty')


def _detail_panel(d):
    chip = ui.tags.span(
        d['information_about'], class_='tl-chip',
        style=f"background:{SUBJECT_COLORS.get(d['information_about'], '#888')}22;"
              f"color:{SUBJECT_COLORS.get(d['information_about'], '#888')};")

    warn = []
    if not d['in_protocol']:
        warn.append(ui.div(
            'Not yet listed in the file-name protocol.', class_='tl-warn'))
    if d['file_count'] == 0:
        warn.append(ui.div(
            'Defined in the protocol, but no file for it on the data wiki yet.',
            class_='tl-warn'))

    contents = [
        ui.div(ui.span(name, class_='tl-content-name'),
               ui.span(str(n), class_='tl-content-count'), class_='tl-content-row')
        for name, n in d['contents']
    ] or [ui.div('—', class_='tl-content-row')]

    files = [ui.tags.li(f, class_='tl-file') for f in d['files']] or \
            [ui.tags.li('No files yet.', class_='tl-file')]

    return ui.div(
        ui.div(chip, class_='tl-chip-row'),
        ui.h4(d['name'], class_='tl-detail-title'),
        ui.p(f"{d['label']} · {d['data_group']} · {d['cohort']}",
             class_='tl-detail-sub'),
        *warn,
        ui.navset_underline(
            ui.nav_panel(
                'Overview',
                _field('Wave name / ID', d['name']),
                _field('Data group', d['data_group']),
                _field('Reporter', d['information_about']),
                _field('Study period', d['period_block'] or '—'),
                _field('Median age (IQR)', d['age']),
                _field('Full range', d['age_range']),
                _field('Age source', d['age_source']),
                _field('Age variable(s)', d['age_variables']),
                ui.div(
                    ui.div('FILES BY CONTENT', class_='tl-section-title'),
                    *contents, class_='tl-content-box'),
            ),
            ui.nav_panel(
                f"Files ({d['file_count']})",
                ui.tags.ul(*files, class_='tl-file-list'),
            ),
        ),
        ui.div(
            ui.p('Use this wave in the comparison below', class_='tl-overlap-hint'),
            ui.input_action_button('tl_add_overlap', '+ Add to sample overlap',
                                   class_='btn tl-overlap-btn'),
            class_='tl-overlap'),
        class_='tl-detail')


def welcome_reactivity(input, output, session=None):

    selected = reactive.value(None)      # wave name, or None
    basket = reactive.value([])          # stub for the sample-overlap tool
    widget_ref = {}                      # holds the live FigureWidget

    def _on_click(trace, points, _state):
        """Pill clicked on the plot -> select it and open the detail panel."""
        if not points.point_inds:
            return
        idx = points.point_inds[0]
        try:
            wave = str(trace.customdata[idx][0])
        except (IndexError, TypeError):
            return
        selected.set(wave)
        if session is not None:
            ui.update_sidebar(PANEL_ID, show=True, session=session)

    @reactive.effect
    @reactive.event(input.tl_close)
    def _close_panel():
        """The cross in the panel header."""
        selected.set(None)
        if session is not None:
            ui.update_sidebar(PANEL_ID, show=False, session=session)

    @output
    @render_widget
    def timeline():
        fig = go.FigureWidget(make_timeline(TIMELINE))
        for trace in fig.data:
            # the period-band trace is a bar too, but carries no customdata
            if trace.type == 'bar' and trace.customdata is not None:
                trace.on_click(_on_click)
        widget_ref['fig'] = fig
        return fig

    @output
    @render.ui
    def wave_panel():
        wave = selected.get()
        if wave is None:
            return _empty_panel()
        detail = wave_detail(TIMELINE, wave)
        return _detail_panel(detail) if detail else _empty_panel()

    @output
    @render.ui
    def overlap_basket():
        waves = basket.get()
        if not waves:
            return ui.div()
        return ui.div(
            ui.div(f'Sample overlap selection ({len(waves)})',
                   class_='tl-section-title'),
            ui.div(*[ui.tags.span(w, class_='tl-basket-chip') for w in waves],
                   class_='tl-basket-row'),
            ui.p('The overlap calculation is still under development.',
                 class_='tl-basket-note'),
            ui.input_action_button('tl_clear_overlap', 'Clear',
                                   class_='btn-sm tl-reset-btn'),
            class_='tl-basket')

    @reactive.effect
    @reactive.event(input.tl_add_overlap)
    def _add_to_basket():
        wave = selected.get()
        if wave and wave not in basket.get():
            basket.set(basket.get() + [wave])

    @reactive.effect
    @reactive.event(input.tl_clear_overlap)
    def _clear_basket():
        basket.set([])

    @reactive.effect
    @reactive.event(input.tl_reset)
    def _reset_zoom():
        fig = widget_ref.get('fig')
        if fig is not None:
            fig.update_xaxes(range=[AXIS_MIN, AXIS_MAX])
