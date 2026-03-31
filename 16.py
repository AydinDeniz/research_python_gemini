import pygame
from pygame.locals import * # Import constants like DOUBLEBUF, OPENGL

from OpenGL.GL import *     # Core OpenGL functions
from OpenGL.GLU import *    # GLU utilities (like gluPerspective)

import os
import sys

# --- OBJ Model Loader Class ---
# This class handles parsing a .obj file and preparing it for OpenGL rendering.
class OBJ:
    def __init__(self, filename, swapyz=False):
        """
        Loads a Wavefront OBJ file from the given filename.
        
        Args:
            filename (str): Path to the .obj file.
            swapyz (bool): If True, swaps Y and Z coordinates during loading.
                           Useful if the model's up-axis differs from OpenGL's.
        """
        self.vertices = []   # Stores (x, y, z) coordinates
        self.normals = []    # Stores (nx, ny, nz) normal vectors (for lighting)
        self.texcoords = []  # Stores (u, v) texture coordinates (not used in this example, but parsed)
        self.faces = []      # Stores face data: (vertex_indices, normal_indices, texcoord_indices, material_name)

        # Parse the OBJ file line by line
        for line in open(filename, "r"):
            if line.startswith('#'): continue # Skip comments
            values = line.split()
            if not values: continue # Skip empty lines

            if values[0] == 'v': # Vertex position
                v = list(map(float, values[1:4]))
                if swapyz: # Optional Y-Z swap
                    v = v[0], v[2], v[1]
                self.vertices.append(v)
            elif values[0] == 'vn': # Vertex normal
                v = list(map(float, values[1:4]))
                if swapyz: # Optional Y-Z swap
                    v = v[0], v[2], v[1]
                self.normals.append(v)
            elif values[0] == 'vt': # Texture coordinate
                self.texcoords.append(list(map(float, values[1:3])))
            # elif values[0] in ('usemtl', 'usemat'):
            #     material = values[1] # For future material loading
            elif values[0] == 'f': # Face definition
                face = []
                texcoords = []
                normals = []
                for v_str in values[1:]:
                    w = v_str.split('/')
                    # OBJ indices are 1-based, so subtract 1 for Python lists
                    face.append(int(w[0])) 
                    if len(w) > 1 and w[1]: # Check if texture coordinate index exists
                        texcoords.append(int(w[1]))
                    else:
                        texcoords.append(0) # Placeholder if no texcoord
                    if len(w) > 2 and w[2]: # Check if normal index exists
                        normals.append(int(w[2]))
                    else:
                        normals.append(0) # Placeholder if no normal
                # Store face data: (vertex_indices, normal_indices, texcoord_indices, material_name)
                # Material is ignored for this basic example.
                self.faces.append((face, normals, texcoords, None)) 

        self.gl_list = 0 # Placeholder for the OpenGL display list ID

    def generate_display_list(self):
        """
        Creates an OpenGL display list from the loaded OBJ data.
        Display lists compile OpenGL commands for faster rendering of static geometry.
        """
        self.gl_list = glGenLists(1) # Generate a new display list ID
        glNewList(self.gl_list, GL_COMPILE) # Start compiling commands into the list
        
        # glFrontFace(GL_CCW) # Define counter-clockwise winding as front-facing
        
        # Iterate through each face and render it
        for face in self.faces:
            vertices, normals, texcoords, material = face

            # Set a default color for the model.
            # For a full implementation, you'd parse .mtl files and set glMaterialfv properties.
            glColor3f(0.7, 0.7, 0.7) # Light grey color

            # Use GL_POLYGON for general faces. For performance,
            # it's often better to triangulate N-gons into GL_TRIANGLES.
            glBegin(GL_POLYGON) 
            
            for i in range(len(vertices)):
                # Apply normal vector for lighting calculations
                if normals[i] > 0:
                    glNormal3fv(self.normals[normals[i] - 1]) # OBJ normals are 1-indexed
                
                # Apply vertex position
                glVertex3fv(self.vertices[vertices[i] - 1]) # OBJ vertices are 1-indexed
            glEnd()
        
        glEndList() # End compiling the display list

# --- Main PyOpenGL Application Class ---
class PyOpenGLApp:
    def __init__(self, width=800, height=600, obj_path=None):
        pygame.init() # Initialize Pygame
        self.width = width
        self.height = height
        
        # Set up the Pygame display with OpenGL context
        self.screen = pygame.display.set_mode((self.width, self.height), DOUBLEBUF | OPENGL)
        pygame.display.set_caption("PyOpenGL 3D Model Viewer")

        self.obj_path = obj_path
        self.obj = None # Will hold the loaded OBJ object

        self.init_opengl() # Configure OpenGL settings
        self.camera_init() # Initialize camera state

        self.running = True # Flag to control the main loop

    def init_opengl(self):
        """Configures initial OpenGL settings."""
        glEnable(GL_DEPTH_TEST) # Enable depth testing to correctly render overlapping polygons
        glEnable(GL_LIGHTING)   # Enable general lighting
        glEnable(GL_LIGHT0)     # Enable light source 0
        glEnable(GL_COLOR_MATERIAL) # Allow glColor to affect material properties
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE) # Map glColor to ambient and diffuse material

        # Define properties for Light 0
        glLightfv(GL_LIGHT0, GL_POSITION, (1.0, 1.0, 1.0, 0.0)) # Directional light from (1,1,1)
                                                                # w=0.0 means it's a directional light (like the sun)
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.2, 0.2, 0.2, 1.0))  # Soft ambient light
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.8, 0.8, 0.8, 1.0))  # Main diffuse light
        glLightfv(GL_LIGHT0, GL_SPECULAR, (1.0, 1.0, 1.0, 1.0)) # Specular highlight (shininess)

        glEnable(GL_NORMALIZE) # Automatically normalize normal vectors after transformations (e.g., scaling)

        # Set up the projection matrix (defines how 3D objects are projected onto 2D screen)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity() # Reset projection matrix
        gluPerspective(45, (self.width / self.height), 0.1, 100.0) # FOV, Aspect Ratio, Near Clip, Far Clip

        # Switch to the modelview matrix (defines camera and object positions)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity() # Reset modelview matrix

        # Load the OBJ model if a path was provided
        if self.obj_path:
            print(f"Attempting to load OBJ: {self.obj_path}")
            try:
                # swapyz=True is often helpful for models exported from Blender, etc.
                self.obj = OBJ(self.obj_path, swapyz=True) 
                self.obj.generate_display_list() # Create OpenGL display list for efficient rendering
                print(f"OBJ '{self.obj_path}' loaded successfully.")
            except Exception as e:
                print(f"Error loading OBJ file '{self.obj_path}': {e}")
                self.obj = None # Fallback to rendering a default cube
        else:
            print("No OBJ path provided. Will render a default cube.")

    def camera_init(self):
        """Initializes camera position and rotation."""
        self.camera_distance = -5.0 # Initial distance from the origin (zoom level)
        self.rotation_x = 0         # Rotation around the X-axis (pitch)
        self.rotation_y = 0         # Rotation around the Y-axis (yaw)
        self.mouse_down = False     # Flag to track if mouse button is pressed
        self.last_mouse_pos = None  # Stores last mouse position for calculating delta movement

    def handle_events(self):
        """Processes Pygame events for user interaction."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False # Exit the application
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1: # Left mouse button
                    self.mouse_down = True
                    self.last_mouse_pos = event.pos # Store current mouse position
                elif event.button == 4: # Scroll wheel up (zoom in)
                    self.camera_distance += 0.5
                elif event.button == 5: # Scroll wheel down (zoom out)
                    self.camera_distance -= 0.5
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    self.mouse_down = False
            elif event.type == pygame.MOUSEMOTION:
                if self.mouse_down:
                    current_mouse_pos = event.pos
                    # Calculate change in mouse position
                    dx, dy = current_mouse_pos[0] - self.last_mouse_pos[0], current_mouse_pos[1] - self.last_mouse_pos[1]
                    self.rotation_y += dx * 0.5 # Update Y-axis rotation (horizontal mouse movement)
                    self.rotation_x += dy * 0.5 # Update X-axis rotation (vertical mouse movement)
                    self.last_mouse_pos = current_mouse_pos # Update last mouse position

    def draw_scene(self):
        """Renders the 3D scene."""
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT) # Clear color and depth buffers
        glLoadIdentity() # Reset the modelview matrix to identity

        # Apply camera transformations (order matters: translate, then rotate)
        glTranslatef(0.0, 0.0, self.camera_distance) # Translate along Z-axis for zoom
        glRotatef(self.rotation_x, 1, 0, 0)          # Rotate around X-axis
        glRotatef(self.rotation_y, 0, 1, 0)          # Rotate around Y-axis

        if self.obj and self.obj.gl_list:
            glCallList(self.obj.gl_list) # Draw the loaded OBJ model using its display list
        else:
            self.draw_cube() # Draw a default cube if no OBJ is loaded or failed to load

        pygame.display.flip() # Swap the front and back buffers to display the rendered frame

    def draw_cube(self):
        """Draws a simple colored cube with normals for lighting."""
        glBegin(GL_QUADS) # Start drawing quadrilaterals
        
        # Define vertices and normals for each face of the cube
        # Front face (Red)
        glColor3f(1.0, 0.0, 0.0) 
        glNormal3f(0.0, 0.0, 1.0) # Normal pointing out of the front face
        glVertex3f( 1.0,  1.0,  1.0)
        glVertex3f(-1.0,  1.0,  1.0)
        glVertex3f(-1.0, -1.0,  1.0)
        glVertex3f( 1.0, -1.0,  1.0)
        
        # Back face (Green)
        glColor3f(0.0, 1.0, 0.0)
        glNormal3f(0.0, 0.0, -1.0)
        glVertex3f( 1.0,  1.0, -1.0)
        glVertex3f( 1.0, -1.0, -1.0)
        glVertex3f(-1.0, -1.0, -1.0)
        glVertex3f(-1.0,  1.0, -1.0)
        
        # Top face (Blue)
        glColor3f(0.0, 0.0, 1.0)
        glNormal3f(0.0, 1.0, 0.0)
        glVertex3f( 1.0,  1.0,  1.0)
        glVertex3f( 1.0,  1.0, -1.0)
        glVertex3f(-1.0,  1.0, -1.0)
        glVertex3f(-1.0,  1.0,  1.0)
        
        # Bottom face (Yellow)
        glColor3f(1.0, 1.0, 0.0)
        glNormal3f(0.0, -1.0, 0.0)
        glVertex3f( 1.0, -1.0,  1.0)
        glVertex3f(-1.0, -1.0,  1.0)
        glVertex3f(-1.0, -1.0, -1.0)
        glVertex3f( 1.0, -1.0, -1.0)
        
        # Right face (Magenta)
        glColor3f(1.0, 0.0, 1.0)
        glNormal3f(1.0, 0.0, 0.0)
        glVertex3f( 1.0,  1.0,  1.0)
        glVertex3f( 1.0, -1.0,  1.0)
        glVertex3f( 1.0, -1.0, -1.0)
        glVertex3f( 1.0,  1.0, -1.0)
        
        # Left face (Cyan)
        glColor3f(0.0, 1.0, 1.0)
        glNormal3f(-1.0, 0.0, 0.0)
        glVertex3f(-1.0,  1.0,  1.0)
        glVertex3f(-1.0,  1.0, -1.0)
        glVertex3f(-1.0, -1.0, -1.0)
        glVertex3f(-1.0, -1.0,  1.0)
        
        glEnd() # End drawing quadrilaterals

    def run(self):
        """Starts the main application loop."""
        print("\n--- Controls ---")
        print("  Left-click and drag: Rotate view")
        print("  Scroll wheel: Zoom in/out")
        print("  Close window: Exit application")
        print("----------------\n")

        while self.running:
            self.handle_events() # Process user input
            self.draw_scene()    # Render the current frame
            pygame.time.wait(10) # Small delay to reduce CPU usage

        pygame.quit() # Uninitialize Pygame modules
        print("Application closed.")

# --- Example Usage ---
if __name__ == "__main__":
    # To test this viewer, you can:
    # 1. Download a simple .obj file (e.g., from Sketchfab, TurboSquid, Free3D).
    # 2. Place the .obj file in the same directory as this script.
    # 3. Update the 'model_file_path' variable below to your file's name.

    # --- Create a dummy OBJ file for out-of-the-box demonstration ---
    dummy_obj_filename = "dummy_cube.obj"
    if not os.path.exists(dummy_obj_filename):
        print(f"Creating a dummy OBJ file '{dummy_obj_filename}' for demonstration.")
        with open(dummy_obj_filename, "w") as f:
            f.write("""# Dummy Cube OBJ
# Vertices
v -1.0 -1.0 1.0
v 1.0 -1.0 1.0
v 1.0 1.0 1.0
v -1.0 1.0 1.0
v -1.0 -1.0 -1.0
v 1.0 -1.0 -1.0
v 1.0 1.0 -1.0
v -1.0 1.0 -1.0

# Normals (one for each face direction)
vn 0.0 0.0 1.0   # Front
vn 0.0 0.0 -1.0  # Back
vn 0.0 1.0 0.0   # Top
vn 0.0 -1.0 0.0  # Bottom
vn 1.0 0.0 0.0   # Right
vn -1.0 0.0 0.0  # Left

# Faces (each vertex/normal index is 1-based)
# f v1//vn1 v2//vn2 v3//vn3 v4//vn4 (vertex index // normal index)
f 1//1 2//1 3//1 4//1  # Front face
f 5//2 8//2 7//2 6//2  # Back face
f 4//3 3//3 7//3 8//3  # Top face
f 1//4 5//4 6//4 2//4  # Bottom face
f 2//5 6//5 7//5 3//5  # Right face
f 5//6 1//6 4//6 8//6  # Left face
""")
        print(f"Dummy OBJ '{dummy_obj_filename}' created. You can replace it with your own OBJ file.")
    
    # --- Configure the model to load ---
    # Set this variable to the path of your .obj file.
    # By default, it will load the 'dummy_cube.obj' created above.
    # If you set it to None, it will render a simple colored cube directly in draw_cube.
    model_file_path = dummy_obj_filename 
    # model_file_path = "path/to/your/custom_model.obj" # Uncomment and change to your actual model path

    # Create and run the application
    app = PyOpenGLApp(obj_path=model_file_path)
    app.run()