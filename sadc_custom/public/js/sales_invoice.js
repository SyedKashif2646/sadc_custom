frappe.ui.form.on("Sales Invoice", {
   
    refresh: function (frm) {
        frm.add_custom_button(__('Prepare XML'), function() {
			// console.log(frm.doc.name)
    // Fetch the related document in "Sales Invoice Additional Fields" based on `sales_invoice` matching `frm.doc.name`
            frappe.db.get_value('Sales Invoice Additional Fields', { sales_invoice: frm.doc.name }, 'name')
                .then((response) => {
                    if (response && response.message && response.message.name) {
                        // console.log(response.message.name)
                        let additional_fields_name = response.message.name;
                        // Pass the fetched document name to download_xml function
                        download_xml(additional_fields_name);
                    } else {
                        console.error("No matching document found or response format issue:", response);
                        frappe.msgprint(__('No matching Sales Invoice Additional Fields document found.'));
                    }
                })
                .catch((error) => {
                    console.error("Error fetching Sales Invoice Additional Fields:", error);
                    frappe.msgprint(__('There was an error while fetching Sales Invoice Additional Fields.'));
                });
        }, __('Embedded PDF'));
		frm.add_custom_button(__('Attach XML To PDF'), function () {
			frappe.confirm(
				__('Are you sure you want to attach the XML files to the PDF?'),
				function () {
					// Call the Python method using frappe.call
					frappe.call({
						method: 'sadc_custom.api.attach_xml_to_pdf',
						args: {
							docname: frm.doc.name,
							doctype: 'Sales Invoice'  // Make sure to change this if you use another DocType
						},
						callback: function (r) {
							if (r.message) {
								frappe.msgprint(__('PDF with XML attached successfully! <br> File URL: {0}', [r.message.file_url]));
								frm.reload_doc();
							}
						},
						freeze: true,
						freeze_message: __('Attaching XML files to PDF...'),
						error: function (error) {
							frappe.msgprint(__('An error occurred while attaching the XML files to the PDF'));
						}
					});
				}
			);
		}, __('Embedded PDF'));
    },
  });
  function download_xml(frm) {
	
    // Open the URL to download XML file using the document name
    window.open("/api/method/sadc_custom.api.download_xml?id=" + frm);
}
