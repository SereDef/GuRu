from shiny import App, ui
from faicons import icon_svg
from pathlib import Path

from definitions.welcome_page_ui import welcome_page
from definitions.overview_page_ui import overview_page
from definitions.variable_page_ui import variable_page
from definitions.datadive_page_ui import datadive_page, datadive_reactivity

from definitions.welcome_page_server import welcome_reactivity
from definitions.overview_page_server import overview_reactivity
from definitions.variable_page_server import variable_reactivity

from definitions.datawiki_page_ui import datawiki_page, datawiki_reactivity

from definitions.publications_page_ui import publications_page

here = Path(__file__).parent

css_file = here / 'css' / 'custom_styles.css'
logo_img = here / 'www'

app_ui = ui.page_fluid(

    ui.include_css(css_file),
    
    # Inlcude custom JS component for discrete slider
    ui.tags.script(src="custom_js_components/nouislider.min.js"),
    ui.tags.script(src="custom_js_components/custom_slider.js"),
    ui.tags.script(src="custom_js_components/custom_slider_binding.js"),
    ui.tags.link(rel="stylesheet", href="custom_js_components/nouislider.min.css"),

    ui.page_navbar(
        # ui.nav_spacer(),
        welcome_page(tab_name='welcome_page'),
        overview_page(tab_name='overview_page'),
        datadive_page(tab_name='datadive_page'),
        variable_page(tab_name='variable_page'),
        datawiki_page(tab_name='datawiki_page'),
        publications_page(tab_name='publications_page'),

        # Push the GitHub link to the top-right corner of the navbar
        ui.nav_spacer(),
        ui.nav_control(
            ui.a(icon_svg('github', height='1.6em'),
                 href='https://github.com/SereDef/GuRu',
                 target='_blank',
                 title='GitHub repository',
                 style='color: var(--genr-blue);')
        ),

        id='main_navbar',
        selected='welcome_page',
        navbar_options=ui.navbar_options(
            position='fixed-top',  # Navbar is pinned at the top
            bg='white'),
        fillable=True,
        padding=[130, 20, 20],  # top, left-right, bottom in px
        window_title='GuRu',
        title=ui.img(src='GuRu_logo.png', alt='Generation R data dictionary app', height='100px'),
    )
)


def server(input, output, session):

    welcome_reactivity(input, output, session)

    overview_reactivity('questionnaire', label = 'Questionnaires')
    overview_reactivity('measurements', label = 'Measurements')

    variable_reactivity('variable')

    datadive_reactivity(input, output)

    datawiki_reactivity(input, output)


app = App(app_ui, server, static_assets=logo_img)
