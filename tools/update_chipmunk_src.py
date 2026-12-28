import subprocess

subprocess.call("git submodule update --remote ../Munk2D", shell=True)
subprocess.call("git submodule status ../Munk2D", shell=True)

print(
    """
Remember to update git version string of chipmunk! At least these files:
    pymunk/_version.py
    README.rst
    """
)
