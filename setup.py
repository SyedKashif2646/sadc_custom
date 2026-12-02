# Copyright (c) 2026, SADC
# License: MIT. See LICENSE

import re

from setuptools import find_packages, setup

with open("sadc_custom/__init__.py", encoding="utf-8") as _f:
    version = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", _f.read()).group(1)

with open("README.md", "r", encoding="utf-8") as f:
	long_description = f.read()

setup(
	name="sadc_custom",
	version=version,
	description="SADC business customisations for ERPNext",
	author="SADC",
	author_email="it@metadaftr.com",
	packages=find_packages(),
	zip_safe=False,
	include_package_data=True,
	package_data={
		"sadc_custom": [
			"fixtures/*.json",
			"data/*.json",
			"public/js/*.js",
			"templates/ksa/*.xml",
			"sadc_custom/doctype/bank_details/*.json",
			"sadc_custom/doctype/bank_details/*.js",
			"modules.txt",
			"patches.txt",
		]
	},
	install_requires=["PyMuPDF"],
	long_description=long_description,
	long_description_content_type="text/markdown",
)
