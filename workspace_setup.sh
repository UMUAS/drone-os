WORKSPACE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Set up a python virtual environment
python3 -m venv --system-site-packages .venv-droneos
source .venv-droneos/bin/activate
pip install opencv-python==4.9.0.80 "numpy<2"

cd $WORKSPACE_DIR

rosdep update
rosdep install --from-paths src --ignore-src -r -y
