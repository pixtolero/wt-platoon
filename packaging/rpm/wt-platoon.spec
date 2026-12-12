Name:           wt-platoon
Version:        @VERSION@
Release:        1%{?dist}
Summary:        War Thunder squadron manager

License:        MIT
URL:            https://github.com/pixtolero/wt-platoon
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4
Requires:       libadwaita
Requires:       python3-requests
Requires:       python3-beautifulsoup4

%description
WT-Platoon tracks your War Thunder squadron: overview, members, squadron
rating history and a tray integration.

%prep
%setup -q

%build

%install
make install DESTDIR=%{buildroot} PREFIX=/usr
install -Dm644 LICENSE %{buildroot}%{_licensedir}/%{name}/LICENSE

%files
%license LICENSE
%{_bindir}/wt-platoon
%{_datadir}/wt-platoon
%{_datadir}/applications/io.github.pixtolero.WTPlatoon.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.pixtolero.WTPlatoon.svg
%{_datadir}/icons/hicolor/symbolic/apps/io.github.pixtolero.WTPlatoon-symbolic.svg

%changelog
* Sun Jan 01 2026 pixtolero <pixtolero@users.noreply.github.com> - @VERSION@-1
- Initial package
