cmake_minimum_required(VERSION 3.22)
project(LunaraUI VERSION 0.1.0 LANGUAGES CXX)

include(GNUInstallDirs)
include(CTest)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Qt6 6.4 REQUIRED COMPONENTS Quick QuickControls2)
qt_standard_project_setup()

# A pure QML module, usable by other applications without linking a custom C++ plugin.
set(module_files
    qml/Lunara/UI/qmldir
    qml/Lunara/UI/Theme.qml
    qml/Lunara/UI/AppWindow.qml
    qml/Lunara/UI/Card.qml
    qml/Lunara/UI/SectionHeading.qml
    qml/Lunara/UI/SettingRow.qml
    qml/Lunara/UI/ActionButton.qml
    qml/Lunara/UI/NavigationItem.qml
    qml/Lunara/UI/Toggle.qml
    qml/Lunara/UI/InputField.qml
    qml/Lunara/UI/ContextMenu.qml
    qml/Lunara/UI/ValueSlider.qml
)
install(FILES ${module_files} DESTINATION "${CMAKE_INSTALL_LIBDIR}/qt6/qml/Lunara/UI")

qt_add_executable(lunara-ui-gallery gallery/main.cpp)
target_link_libraries(lunara-ui-gallery PRIVATE Qt6::Quick Qt6::QuickControls2)
qt_add_resources(lunara-ui-gallery lunara_module
    PREFIX "/qt/qml"
    BASE "${CMAKE_CURRENT_SOURCE_DIR}/qml"
    FILES ${module_files}
)
qt_add_resources(lunara-ui-gallery lunara_gallery
    PREFIX "/"
    FILES gallery/Main.qml
)

if(BUILD_TESTING)
    find_package(Qt6 6.4 REQUIRED COMPONENTS QuickTest)
    qt_add_executable(lunara-ui-tests tests/main.cpp)
    target_link_libraries(lunara-ui-tests PRIVATE Qt6::QuickTest)
    add_test(NAME lunara-ui-controls
        COMMAND lunara-ui-tests -input "${CMAKE_CURRENT_SOURCE_DIR}/tests"
                -import "${CMAKE_CURRENT_SOURCE_DIR}/qml")
    set_tests_properties(lunara-ui-controls PROPERTIES TIMEOUT 60
        ENVIRONMENT "QT_QUICK_CONTROLS_STYLE=Fusion")
endif()
