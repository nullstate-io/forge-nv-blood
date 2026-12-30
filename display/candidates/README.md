# Candidate 4K240 Configs (NOT INSTALLED)

- `c-cvt-rb2-240.conf`: Custom CVT-RB2 `3840x2160@240` ModeLine (lower blanking / lower pixel clock than the DisplayID DTD's `2462.46 MHz`). Requires Xorg restart.
- `d-8bpc-frl.conf`: Caps `nvidia-modeset max_output_color_depth=8` (default is `10`) to reduce DSC compression ratio on 4K240 RGB. Requires `update-initramfs -u` + reboot.
- **Why no `edid-pa32ucdm-420.bin`?** The PA32UCDM EDID only lists 4K240 as a DisplayID 1.2 DTD (`Block 2`), NOT as a CTA-861 VIC inside the `YCbCr 4:2:0 Capability Map Data Block` (`VIC 118/117/97/96` only). Simply clearing the `DSC_1p2` bit without rewriting CTA-861/DisplayID blocks to declare 4K240 as 4:2:0-only will reject 4K240 rather than switch it to 4:2:0.
