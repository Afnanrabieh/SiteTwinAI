"""Recreate LivingBIM IFC and conservative scan outputs without registration."""
from pathlib import Path
import logging
from sitetwin.ifc_design import convert_ifc
from sitetwin.livingbim import process_pts
from examples.build_handoff import main as build_manifest

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/livingbim/extracted/L3_C102'
OUT=ROOT/'outputs/livingbim'

def main():
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    design=convert_ifc(DATA/'L3_HW_C102.ifc',OUT/'design',spacing_m=.03,voxel_m=.03,seed=42)
    scan=process_pts(DATA/'L3_C102.pts',OUT/'handoff_scan',voxel_sizes=(.01,),apply_sor=False)
    build_manifest()
    print(f"Design: {design['processed_points']:,} points; scan: {scan['cases'][0]['final_points']:,} points")
    print('WARNING: scan units and frame are unverified. No registration was performed.')
if __name__=='__main__':main()
