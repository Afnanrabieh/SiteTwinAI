"""Re-run the smaller-voxel SOR comparison on the entire LivingBIM scan."""
from pathlib import Path
import logging
from sitetwin.livingbim import process_pts
ROOT=Path(__file__).resolve().parents[1]

def main():
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    source=ROOT/'data/livingbim/extracted/L3_C102/L3_C102.pts'
    out=ROOT/'outputs/livingbim/sensitivity'
    result=process_pts(source,out,voxel_sizes=(.01,.02),neighbors=20,ratio=2.0)
    for case in result['cases']:print(case['voxel_size_native'],case['final_points'])
if __name__=='__main__':main()
