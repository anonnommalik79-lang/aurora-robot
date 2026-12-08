from setuptools import find_packages, setup

package_name = "aurora_simulation"

setup(
    name=package_name,
    version="1.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="AURORA team",
    maintainer_email="aurora@example.com",
    description="AURORA simulation helpers",
    license="Apache-2.0",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "world_controller = aurora_simulation.world_controller:main",
            "scenario = aurora_simulation.scenario:main",
            "cinematic_director = aurora_simulation.cinematic_director:main",
        ],
    },
)
