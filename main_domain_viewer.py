import datetime as dt
import pandas as pd
import requests
from pathlib import Path
from plotly.offline import plot

import json

from domain_viewer.data_processing import load_data, ZONES, VHS # add_vh_exchange
from domain_viewer.fbmc_domain import FBDomainPlots
from domain_viewer.extended_lta_inclusion import calculate_FB_exchange
from domain_viewer.fbmc_domain_plot import create_fb_domain_plot

if __name__ == "__main__":
    # Setup 
    date = "2026-11-30" # Businessday
    hour = "22" # Hour in CET
    minutes = "00"
    # domain_x = ["AT", "DE"] # Domain x-Axis
    # domain_y = ["AT", "HU"] # Domain y-Axis
    domain_x = ["DE", "FR"]
    domain_y = ["DE", "NL"]
    
    shift_mcp = True # Shift Domain to Market Clearing Point

    request_session = requests.Session()
    request_session.headers.update({
        'user-agent': 'riw@50Hertz',
        'Authorization': 'DomainViewer'
    })
    
    # Read Proxy File if it exists. 
    if Path.cwd().joinpath("proxy.json").is_file():
        with open(Path.cwd().joinpath("proxy.json"), 'r') as f:
            proxy = json.load(f)
        request_session.proxies.update(proxy)

    mtu = pd.Timestamp(
        dt.datetime.strptime(f"{date}T{str(hour).zfill(2)}{minutes}", "%Y-%m-%dT%H%M")
        ).tz_localize("Europe/Berlin")
    

    print(mtu)

    # Read Data from JAO
    data = load_data(mtu, request_session, force_reload=False)
    domain = data["domain"].copy()
    # tmp = data["exchange"].copy()
    mcp = data["mcp"].loc[mtu.isoformat()].copy()
    lta = data["lta"].copy().fillna(0)
    domain["ram"] -= domain[["ALBE", "ALDE"]]@mcp[["ALBE", "ALDE"]]
    mcp = mcp[ZONES].fillna(0)
    
    tmp = []
    for vh in VHS:
        # vh = "NL_DK1_COBRA"
        tmp_mcp = mcp[vh] if mcp[vh] else 0
        t = vh.split("_")[0] if tmp_mcp > 0 else vh
        f = vh if tmp_mcp > 0 else vh.split("_")[0] 
        tmp.append({"from": f, "to": t, "mtu": mtu, "exchange": abs(tmp_mcp)})
        tmp.append({"from": t, "to": f, "mtu": mtu, "exchange": 0})
    
    exchange = pd.concat([data["exchange"], pd.DataFrame(tmp).set_index(["from", "to"])])
    # ttmp = add_vh_exchange(data["exchange"], mcp, mtu)
    # exchange = add_vh_exchange(data["exchange"], mcp, mtu)
    
    cond = (
        exchange.index.get_level_values("from").isin(ZONES)
        &exchange.index.get_level_values("to").isin(ZONES)
    )
    exchange = exchange[cond]
    
    # check_mcp = {}
    # for z in ZONES:
        # check_mcp[z] = (exchange.xs(z, level="from").exchange.sum() - exchange.xs(z, level="to").exchange.sum()) - mcp[z]
    
    # Calculate Extended LTA Inclusion (ELI) Flow Components
    eli_exchange, eli_np, ram_correction, alpha = calculate_FB_exchange(domain, lta, ZONES, mcp, exchange)
    
    # ELI calculation can cause issues, these are reflected in ram_corrections 
    # (that are expected to be very small)
    domain.loc[ram_correction.index, "ram"] += ram_correction.ram
    domain.loc[:, "ram"] *= alpha
    if not ram_correction.empty:
        df_ram_correction = domain.loc[ram_correction.index, ["cb", "co", "ram"]]
        df_ram_correction["ram_correction"] = ram_correction.ram
        print("RAM Correction", df_ram_correction)

    # Calculate flow-based Domain, i.e. creating the relevant plot-points and lines
    fbmc = FBDomainPlots(ZONES, domain)
    fb_domain = fbmc.generate_flowbased_domain(
        domain_x=domain_x,
        domain_y=domain_y,
        mtu=mtu,
        exchange=eli_exchange if shift_mcp else None,
        lta_domain=None,
    )

    # Create plot. 
    fig = create_fb_domain_plot(
        fb_domain,
        eli_exchange,
        ZONES,
        None,
        alpha,
        show_plot=True
    )

    # Write domain plot as html and open
    fig.write_html("fb_domain.html", full_html=False, include_plotlyjs='cdn')

    plot(fig)
