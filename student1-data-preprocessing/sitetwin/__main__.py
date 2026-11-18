import argparse
import logging
from .core import Config, DataError, run_pipeline

def main():
    p = argparse.ArgumentParser(description='Prepare design and as-built point clouds; no alignment is performed.')
    p.add_argument('--design', required=True)
    p.add_argument('--as-built', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--design-unit', required=True, choices=['m','cm','mm','ft'])
    p.add_argument('--as-built-unit', required=True, choices=['m','cm','mm','ft'])
    p.add_argument('--output-unit', default='m', choices=['m','cm','mm','ft'])
    p.add_argument('--voxel-size', type=float, default=0.05, help='Size in output units')
    p.add_argument('--nb-neighbors', type=int, default=20)
    p.add_argument('--std-ratio', type=float, default=2.0)
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    try:
        run_pipeline(a.design, a.as_built, a.output, Config(a.design_unit, a.as_built_unit, a.output_unit, a.voxel_size, a.nb_neighbors, a.std_ratio))
    except (DataError, OSError) as exc:
        p.exit(2, f'Error: {exc}\n')
if __name__ == '__main__':
    main()
