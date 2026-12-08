import os
from glob import glob

from setuptools import find_packages, setup

package_name = "aurora_dashboard"


def web_files():
    out = []
    for path in glob("web/**/*", recursive=True):
        if os.path.isfile(path):
            out.append((os.path.join("share", package_name, os.path.dirname(path)), [path]))
    return out


setup(
    name=package_name,
    version="1.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ] + web_files(),
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="AURORA team",
    maintainer_email="aurora@example.com",
    description="AURORA CONTROL dashboard bridge",
    license="Apache-2.0",
    tests_require=["pytest"],
    entry_points={"console_scripts": ["dashboard_bridge = aurora_dashboard.bridge:main"]},
)
