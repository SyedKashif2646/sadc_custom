# Copyright (c) 2026, SADC
# License: MIT. See LICENSE

from setuptools import find_packages, setup

from sadc_custom import __version__ as version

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
