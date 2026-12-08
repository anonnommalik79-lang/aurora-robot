from setuptools import find_packages, setup

package_name = "aurora_core"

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
    description="AURORA-01 robot software nodes",
    license="Apache-2.0",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "mission_manager = aurora_core.mission_manager:main",
            "safety_monitor = aurora_core.safety_monitor:main",
            "battery_manager = aurora_core.battery_manager:main",
            "telemetry_manager = aurora_core.telemetry_manager:main",
            "diagnostics_manager = aurora_core.diagnostics_manager:main",
        ],
    },
)
