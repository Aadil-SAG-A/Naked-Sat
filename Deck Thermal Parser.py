import re
import os
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import configparser
from itertools import cycle

# --- CONFIGURATION & SETUP ---

def get_config(script_dir):
    """Reads settings from config_deck.ini."""
    config = configparser.ConfigParser()
    config_path = os.path.join(script_dir, 'config_deck.ini')
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file not found at '{config_path}'. Please create it.")
    config.read(config_path)
    return config

# --- DATA PARSING ---

def parse_deck_output(filepath):
    """Parses a .out file where submodels are named '{Deck}_{Component}'."""
    print(f"🚀 Starting to parse file: {filepath}")
    if not os.path.exists(filepath):
        print(f"Error: File not found at '{filepath}'")
        return None

    time_pattern = re.compile(r"^\s*PROBLEM TIME\s+TIMEN\s*=\s*([\d\.]+)")
    submodel_pattern = re.compile(r"^\s*SUBMODEL NAME\s*=\s*([\w\d_]+)")
    temp_pattern = re.compile(r"T\s+\d+=\s*([\d\.\-E\+e]+)")

    data = {}
    current_time = None
    current_deck = None
    current_component = None

    with open(filepath, 'r') as f:
        for line in f:
            time_match = time_pattern.search(line)
            if time_match:
                current_time = float(time_match.group(1))
                if current_time not in data:
                    data[current_time] = {}
                continue

            submodel_match = submodel_pattern.search(line)
            if submodel_match:
                submodel_name = submodel_match.group(1)
                parts = submodel_name.split('_', 1)
                if len(parts) == 2:
                    current_deck, current_component = parts
                else:
                    current_deck, current_component = "UNKNOWN", submodel_name
                continue

            if all([current_time, current_deck, current_component]):
                temperatures = [float(t) for t in temp_pattern.findall(line)]
                if temperatures:
                    if current_deck not in data[current_time]:
                        data[current_time][current_deck] = {}
                    if current_component not in data[current_time][current_deck]:
                        data[current_time][current_deck][current_component] = []
                    data[current_time][current_deck][current_component].extend(temperatures)

    print("✅ Parsing complete.")
    return data

def create_dataframe(parsed_data):
    """Converts the parsed data dictionary into a pandas DataFrame."""
    records = []
    for time, decks in parsed_data.items():
        for deck, components in decks.items():
            for component, temps in components.items():
                if temps:
                    records.append({
                        'Time (s)': time, 'Deck': deck, 'Component': component,
                        'Min_Temp': min(temps), 'Max_Temp': max(temps), 'Avg_Temp': sum(temps) / len(temps),
                    })
    if not records: return None
    df = pd.DataFrame(records)
    df['Time (min)'] = df['Time (s)'] / 60.0
    return df.sort_values(by=['Deck', 'Component', 'Time (min)']).reset_index(drop=True)

# --- PLOTTING FUNCTIONS ---

def setup_plot(config):
    """Creates a matplotlib figure and axis with general styling."""
    gs = config['GENERAL_PLOT_SETTINGS']
    plt.rcParams['font.family'] = gs.get('font_family')
    fig, ax = plt.subplots(figsize=(gs.getfloat('figure_width'), gs.getfloat('figure_height')))
    ax.grid(True, which='both', color='lightgray', linestyle='--', linewidth=0.75)
    for spine in ax.spines.values():
        spine.set_linewidth(1.5)
        spine.set_edgecolor('black')
    return fig, ax

def style_plot(ax, config, title, data_min_temp=None, data_max_temp=None):
    """Applies common styling like labels, titles, and ticks to a plot."""
    gs = config['GENERAL_PLOT_SETTINGS']
    ax.set_title(title, fontsize=gs.getint('title_fontsize'), fontweight='bold')
    ax.set_xlabel('Time (minutes)', fontsize=gs.getint('label_fontsize'), fontweight='bold')
    ax.set_ylabel('Temperature (°C)', fontsize=gs.getint('label_fontsize'), fontweight='bold')
    ax.tick_params(axis='both', which='major', labelsize=gs.getint('axis_fontsize'))
    ax.tick_params(axis='x', rotation=90)
    
    ax.xaxis.set_major_locator(mticker.MultipleLocator(gs.getfloat('x_tick_interval')))
    ax.yaxis.set_major_locator(mticker.MultipleLocator(gs.getfloat('y_tick_interval')))

    # Smart Y-axis scaling
    y_range_str = gs.get('y_axis_range')
    if y_range_str.lower() != 'auto' and data_min_temp is not None:
        y_min_pref, y_max_pref = map(float, y_range_str.split(','))
        if data_min_temp >= y_min_pref and data_max_temp <= y_max_pref:
            ax.set_ylim(y_min_pref, y_max_pref)

    # --- NEW: Apply X-axis range from config ---
    x_range_str = gs.get('x_axis_range')
    if x_range_str.lower() != 'auto':
        x_min_str, x_max_str = [x.strip() for x in x_range_str.split(',')]
        x_min = float(x_min_str) if x_min_str.lower() != 'auto' else None
        x_max = float(x_max_str) if x_max_str.lower() != 'auto' else None
        ax.set_xlim(left=x_min, right=x_max)

def plot_consolidated(df, deck_name, config, output_dir, zoomed=False):
    """Plots all components of a single deck on one graph."""
    fig, ax = setup_plot(config)
    gs = config['GENERAL_PLOT_SETTINGS']
    ts = config['TITLE_SETTINGS']
    colors = cycle(gs.get('color_cycle').replace(' ', '').split(','))
    
    deck_df = df[df['Deck'] == deck_name]
    for component in deck_df['Component'].unique():
        component_df = deck_df[deck_df['Component'] == component]
        ax.plot(component_df['Time (min)'], component_df['Avg_Temp'], 
                label=component, color=next(colors), linewidth=gs.getfloat('line_thickness'))
    
    data_min = deck_df['Avg_Temp'].min()
    data_max = deck_df['Avg_Temp'].max()
    
    # --- EDITED: Use title format from config ---
    if zoomed:
        zs = config['ZOOMED_PLOT_SETTINGS']
        start, end = map(float, zs.get('time_range_minutes').split(','))
        ax.set_xlim(start, end)
        zoomed_df = deck_df[(deck_df['Time (min)'] >= start) & (deck_df['Time (min)'] <= end)]
        if not zoomed_df.empty:
            data_min = zoomed_df['Avg_Temp'].min()
            data_max = zoomed_df['Avg_Temp'].max()
        title_format = ts.get('zoomed_consolidated_title')
        filename = f"Consolidated_{deck_name}_Zoomed"
    else:
        title_format = ts.get('consolidated_title')
        filename = f"Consolidated_{deck_name}"
    
    title = title_format.format(deck=deck_name)
    style_plot(ax, config, title, data_min, data_max)
    
    legend = ax.legend(title='Components', fontsize=gs.getint('legend_fontsize'), loc='upper right')
    legend.get_frame().set_alpha(1.0)
    plt.savefig(os.path.join(output_dir, f"{filename}.png"), dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"  ✔️ Saved consolidated plot for Deck {deck_name}" + (" (Zoomed)" if zoomed else ""))

def plot_individual(df, deck, component, config, output_dir, last_two_orbits=False):
    """Plots a detailed (Min/Max/Avg) profile for a single component."""
    fig, ax = setup_plot(config)
    gs = config['GENERAL_PLOT_SETTINGS']
    ts = config['TITLE_SETTINGS']
    
    comp_df = df[(df['Deck'] == deck) & (df['Component'] == component)]
    ax.plot(comp_df['Time (min)'], comp_df['Max_Temp'], label='Max Temp', color='red', linewidth=gs.getfloat('line_thickness'))
    ax.plot(comp_df['Time (min)'], comp_df['Avg_Temp'], label='Avg Temp', color='green', linewidth=gs.getfloat('line_thickness'))
    ax.plot(comp_df['Time (min)'], comp_df['Min_Temp'], label='Min Temp', color='blue', linewidth=gs.getfloat('line_thickness'))
    
    data_min = comp_df['Min_Temp'].min()
    data_max = comp_df['Max_Temp'].max()
    
    # --- EDITED: Use title format from config and fix negative time bug ---
    if last_two_orbits:
        orbit_mins = config['ORBIT'].getfloat('orbit_duration_minutes')
        end_time = comp_df['Time (min)'].max()
        start_time = end_time - (2 * orbit_mins)
        # --- FIX: Ensure start time is not negative ---
        start_time = max(0, start_time)
        ax.set_xlim(start_time, end_time)
        
        orbit_df = comp_df[(comp_df['Time (min)'] >= start_time) & (comp_df['Time (min)'] <= end_time)]
        if not orbit_df.empty:
            data_min = orbit_df['Min_Temp'].min()
            data_max = orbit_df['Max_Temp'].max()
        
        title_format = ts.get('last_2_orbit_title')
        filename = f"Profile_{deck}_{component}_Last2Orbits"
    else:
        title_format = ts.get('full_profile_title')
        filename = f"Profile_{deck}_{component}"

    title = title_format.format(component=component.replace('_', ' ').upper(), deck=deck)
    style_plot(ax, config, title, data_min, data_max)
    
    legend = ax.legend(fontsize=gs.getint('legend_fontsize'), loc='upper right')
    legend.get_frame().set_alpha(1.0)
    plt.savefig(os.path.join(output_dir, f"{filename}.png"), dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"  ✔️ Saved profile plot for {deck}_{component}" + (" (Last 2 Orbits)" if last_two_orbits else ""))

# --- MAIN EXECUTION ---

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    try:
        config = get_config(script_dir)
        inp = config['INPUT']
        pt = config['PLOT_TYPES']
        fs = config['FOLDER_SETTINGS']
        
        base_output_dir = os.path.join(script_dir, "deck_analysis_output")
        folder_paths = {
            'consolidated': os.path.join(base_output_dir, fs.get('consolidated_folder')),
            'zoomed': os.path.join(base_output_dir, fs.get('zoomed_consolidated_folder')),
            'full': os.path.join(base_output_dir, fs.get('full_profile_folder')),
            'orbit': os.path.join(base_output_dir, fs.get('last_2_orbit_folder')),
        }
        for path in folder_paths.values():
            os.makedirs(path, exist_ok=True)
        
        full_filepath = os.path.join(script_dir, inp.get('input_filename'))
        parsed_data = parse_deck_output(full_filepath)
        if not parsed_data: return
        
        df = create_dataframe(parsed_data)
        if df is None:
            print("❌ No data records were created. Cannot generate plots.")
            return
            
        unique_decks = df['Deck'].unique()
        
        print("\n📈 Generating requested plots...")

        if pt.getboolean('generate_consolidated_deck_plots'):
            for deck in unique_decks:
                plot_consolidated(df, deck, config, folder_paths['consolidated'], zoomed=False)

        if pt.getboolean('generate_zoomed_consolidated_plots'):
            for deck in unique_decks:
                plot_consolidated(df, deck, config, folder_paths['zoomed'], zoomed=True)

        if pt.getboolean('generate_full_profile_plots'):
            for _, row in df[['Deck', 'Component']].drop_duplicates().iterrows():
                plot_individual(df, row['Deck'], row['Component'], config, folder_paths['full'], last_two_orbits=False)

        if pt.getboolean('generate_last_2_orbit_plots'):
            for _, row in df[['Deck', 'Component']].drop_duplicates().iterrows():
                plot_individual(df, row['Deck'], row['Component'], config, folder_paths['orbit'], last_two_orbits=True)

        print("\n🎉 All done! Check the 'deck_analysis_output' folder and its new subdirectories.")

    except Exception as e:
        print(f"\n❌ An error occurred: {e}")

if __name__ == "__main__":
    main()

